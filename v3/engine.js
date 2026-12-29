/* ============================================================
 * 年龄走格人生模拟 · 单局核心循环引擎 V3
 * 纯逻辑模块（无 DOM 依赖），浏览器与 Node 均可运行。
 *
 * 设计原则：
 *   1. 引擎不内置任何格子/事件/选项内容，全部内容来自构建期由
 *      configdb 读取器导出的快照 snapshot（唯一数据源 = 18 份 CSV）。
 *   2. 结算公式与顺序对齐 single_generation_model_v02.py
 *      （已跑通 800 局/策略的权威实现），新增事件选项分支。
 *   3. 随机数使用带种子的确定性 RNG，支持同种子复现。
 * ============================================================ */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.AgeGridEngine = factory();
})(typeof self !== 'undefined' ? self : this, function () {
  'use strict';

  /* ---------- 引擎级常量（配置表未提供对应参数，沿用 V0.2 锁定口径） ---------- */
  const ENGINE_CONST = {
    PROJECT_PRESSURE_PER_YEAR: 6,   // 项目进行中每年额外压力
    PROJECT_FAIL_PRESSURE: 10,      // 项目失败（保本兜底）压力
    SOCIAL_RANDOM_LO: 0.45,         // 人脉成长随机因子下限
    SOCIAL_RANDOM_HI: 1.55,         // 人脉成长随机因子上限
  };

  /* ---------- 确定性 RNG（mulberry32） ---------- */
  function createRng(seed) {
    let a = seed >>> 0;
    function next() {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    return {
      next,
      uniform: (lo, hi) => lo + next() * (hi - lo),
      randint: (lo, hi) => lo + Math.floor(next() * (hi - lo + 1)),
      get seed() { return seed; },
    };
  }

  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function round2(v) { return Math.round(v * 100) / 100; }
  function roundMoney(v) { return Math.round(v); }

  /* ---------- 条件/指标解析（与 configdb/validator.py 同口径） ---------- */
  const METRIC_NAMES = {
    '学业值': 'academic', '学业': 'academic',
    '沟通': 'comm', '创作': 'creation', '人脉': 'network',
    '净资产': 'net', '退休净资产': 'net', '现金': 'cash', '负债': 'debt',
    '打工占比': 'job', '副业占比': 'side',
  };
  const METRIC_RE = /(学业值|学业|沟通|创作|人脉|净资产|退休净资产|现金|负债|打工占比|副业占比)\s*(≥|≤|>|<)\s*([0-9]+(?:\.[0-9]+)?)(%?)/;

  function compare(actual, op, expected) {
    if (op === '≥' || op === '>=') return actual >= expected;
    if (op === '≤' || op === '<=') return actual <= expected;
    if (op === '>') return actual > expected;
    return actual < expected;
  }

  function evalClause(clause, game) {
    const s = game.state;
    clause = clause.trim();

    if (clause === '存在进行中项目') return !!s.activeProject;

    // 19.17：NPC 好感条件（NPC-05好感≥40）
    const npcM = clause.match(/^(NPC-\d+)好感\s*(≥|≤|>|<)\s*(\d+)$/);
    if (npcM) {
      return compare(s.npcFavor[npcM[1]] || 0, npcM[2], parseFloat(npcM[3]));
    }

    const m = clause.match(METRIC_RE);
    if (m) {
      let expected = parseFloat(m[3]);
      if (m[4] === '%') expected /= 100;
      const key = METRIC_NAMES[m[1]];
      let actual;
      if (key === 'job' || key === 'side') actual = s.pending.allocation[key];
      else if (key === 'net') actual = s.cash - s.debt;
      else actual = s[key];
      return compare(actual, m[2], expected);
    }
    s.warnings.push('未知条件语法，默认放行：' + clause);
    return true;
  }

  function evalCondition(text, game) {
    if (!text) return { ok: true, reason: '' };
    const clauses = text.split(/[;；]/).map(x => x.trim()).filter(Boolean);
    for (const c of clauses) {
      if (!evalClause(c, game)) return { ok: false, reason: c };
    }
    return { ok: true, reason: '' };
  }

  /* ============================================================
   * 19.17 NPC 好感独立成长线 + 传家宝 buff
   * ============================================================ */
  const DEFAULT_BUFFS = {
    initialAcademic: 0,      // 书香门第：学业起始 ADD_FLAT
    learningRate: 0,         // 书香门第：学习效率 ADD_RATE
    networkRate: 0,          // 街坊人脉：人脉获取 ADD_RATE
    projectSuccessRate: 0,   // 生意经：项目成功率 ADD_RATE
    pressureReduction: 0,    // 抗压体质：正向压力减免 ADD_RATE
    exitRevenueRate: 0,      // 商业眼光：退出收益 ADD_RATE
  };

  function mergeBuffs(b) {
    const out = Object.assign({}, DEFAULT_BUFFS);
    if (b) Object.keys(out).forEach(k => { if (b[k]) out[k] += b[k]; });
    return out;
  }

  /** NPC 在册阶段判断：npc.阶段 形如 "S04-S05"，对应当前年龄所处 stage */
  function npcActiveAt(snapshot, npc, age) {
    const m = String(npc.阶段 || '').match(/^S(\d{2})(?:-S(\d{2}))?$/);
    if (!m) return true;
    const from = 'S' + m[1], to = 'S' + (m[2] || m[1]);
    const stage = snapshot.stages.find(x => age >= x.开始年龄 && age <= x.结束年龄);
    if (!stage) return false;
    return stage.阶段ID >= from && stage.阶段ID <= to;
  }

  /** 当前好感命中的最高档位（npc_affinity 行） */
  function npcTierAt(snapshot, npcId, favor) {
    const rows = (snapshot.npcAffinity && snapshot.npcAffinity[npcId]) || [];
    let tier = null;
    for (const row of rows) { if (favor >= row.阈值) tier = row; }
    return tier;
  }

  /** 汇总在册 NPC 的当前档位被动效果 */
  function collectNpcEffects(snapshot, state) {
    const fx = {
      academicYear: 0, pressureReduce: 0, pressureReduceHigh: 0, sideBonus: 0, prepBonus: 0,
      cooldownReduce: 0, diceBonus: {}, active: [],
    };
    snapshot.npcs.forEach(npc => {
      if (!npcActiveAt(snapshot, npc, state.age)) return;
      const favor = state.npcFavor[npc.NPCID] || 0;
      const tier = npcTierAt(snapshot, npc.NPCID, favor);
      fx.active.push({
        id: npc.NPCID, name: npc.名称, favor: round2(favor),
        tier: tier ? tier.档位名 : '初识',
      });
      if (!tier) return;
      fx.academicYear += tier.学业年增 || 0;
      // 19.18：「压力年减条件=高压」的档位（母亲·家人）仅在年初压力 > PRESSURE_HIGH 时生效
      if (tier.压力年减条件 === '高压') fx.pressureReduceHigh += tier.压力年减 || 0;
      else fx.pressureReduce += tier.压力年减 || 0;
      fx.sideBonus += tier.副业收益加成 || 0;
      fx.prepBonus += tier.准备度加成 || 0;
      fx.cooldownReduce = Math.max(fx.cooldownReduce, tier.冷却减免 || 0);
      if (tier.判定事件 && (tier.判定骰点加成 || 0) > 0) {
        String(tier.判定事件).split(/[;；]/).forEach(ev => {
          const key = ev.trim();
          if (key) fx.diceBonus[key] = Math.max(fx.diceBonus[key] || 0, tier.判定骰点加成);
        });
      }
    });
    return fx;
  }

  /* ============================================================
   * createGame
   * ============================================================ */
  function createGame(snapshot, opts) {
    opts = opts || {};
    const rng = createRng(opts.seed != null ? opts.seed : 20260601);
    const buffs = mergeBuffs(opts.buffs);
    const generation = opts.generation || 1;

    const npcFavor = {};
    (snapshot.npcs || []).forEach(npc => {
      npcFavor[npc.NPCID] = npc.固定好感 != null ? npc.固定好感 : (npc.初始好感 || 0);
    });

    const state = {
      ageIndex: 0,
      age: snapshot.params.START_AGE,
      cash: 0,
      debt: 0,
      pressure: 0,
      academic: clamp(buffs.initialAcademic || 0, 0, snapshot.params.ACADEMIC_MAX),
      network: 0,
      comm: 1,
      creation: 1,
      salary: 0,
      cooldownUntil: 0,
      activeProject: null,                // {tier, yearsLeft, capital}
      tokens: new Set(),
      goalsAchieved: new Set(),
      codexUnlocked: new Set(),
      npcFavor,                           // NPCID -> 0-100 好感（19.17）
      npcSixUsed: {},                     // NPCID -> 是否已用掉 D-SOCIAL 6 点「直接进下一档」
      years: [],
      warnings: [],
      pending: {
        eventChoices: {},
        allocation: { learn: 0, job: 0, side: 0, rest: 0, social: 0 },
        tierId: 'CT-02',
      },
      finished: false,
    };

    const game = {
      snapshot,
      rng,
      state,
      buffs,
      generation,
      ENGINE_CONST,
      evalCondition: (text) => evalCondition(text, game),
      efficiency: () => pressureEfficiency(state.pressure, snapshot.params),
      metricValue: (name) => (name === 'net' ? state.cash - state.debt : state[name]),
      npcTier: (npcId) => npcTierAt(snapshot, npcId, state.npcFavor[npcId] || 0),
      npcEffects: () => collectNpcEffects(snapshot, state),
      chooseOption,
      setAllocation,
      setTier,
      canSettle,
      settle,
      currentGrid: () => snapshot.grids[state.ageIndex],
      currentEvents,
      optionAvailability,
      restart: (newSeed) => createGame(snapshot, {
        seed: newSeed != null ? newSeed : rng.seed, buffs, generation,
      }),
    };
    return game;
  }

  function currentEvents() {
    const grid = this.currentGrid();
    const ids = (grid.特殊事件 || '').split(';').map(x => x.trim()).filter(Boolean);
    return ids.map(id => this.snapshot.events[id]);
  }

  /* ---------- 压力效率 ---------- */
  function pressureEfficiency(pressure, p) {
    if (pressure <= p.PRESSURE_FREE) return 1;
    if (pressure <= p.PRESSURE_HIGH) {
      return 1 - p.EFF_MID_SLOPE * (pressure - p.PRESSURE_FREE) /
        (p.PRESSURE_HIGH - p.PRESSURE_FREE);
    }
    const highBase = 1 - p.EFF_MID_SLOPE;
    return Math.max(p.EFF_MIN,
      highBase - p.EFF_HIGH_SLOPE * (pressure - p.PRESSURE_HIGH) /
      (p.PRESSURE_MAX - p.PRESSURE_HIGH));
  }

  function optionAvailability(eventId, optionId) {
    const opt = this.snapshot.options[eventId + '|' + optionId];
    if (!opt) return { ok: false, reason: '选项不存在' };
    if (opt.解锁 && /^PROJ-T[123]$/.test(opt.解锁) && this.state.age < this.state.cooldownUntil) {
      return { ok: false, reason: '项目冷却中（至 ' + this.state.cooldownUntil + ' 岁）' };
    }
    return evalCondition(opt.条件, this);
  }

  function chooseOption(eventId, optionId) {
    const avail = this.optionAvailability(eventId, optionId);
    if (!avail.ok) return { ok: false, reason: avail.reason };
    this.state.pending.eventChoices[eventId] = optionId;
    return { ok: true };
  }

  function setAllocation(key, value) {
    const p = this.snapshot.params;
    const units = clamp(Math.round(value / p.ALLOC_STEP), 0, 1 / p.ALLOC_STEP);
    this.state.pending.allocation[key] = round2(units * p.ALLOC_STEP);
    return this.state.pending.allocation[key];
  }

  function setTier(tierId) {
    if (!this.snapshot.tiers[tierId]) return { ok: false, reason: '消费档位不存在' };
    this.state.pending.tierId = tierId;
    return { ok: true };
  }

  function canSettle() {
    const s = this.state;
    const p = this.snapshot.params;
    for (const ev of this.currentEvents()) {
      if (!s.pending.eventChoices[ev.事件ID]) {
        return { ok: false, reason: '还有特殊事件未选择：' + ev.名称 };
      }
    }
    const a = s.pending.allocation;
    const sum = round2(a.learn + a.job + a.side + a.rest + a.social);
    if (Math.abs(sum - p.ALLOC_SUM) > 1e-9) {
      return { ok: false, reason: '时间分配总和须为 100%，当前 ' + Math.round(sum * 100) + '%' };
    }
    return { ok: true, reason: '' };
  }

  /* ============================================================
   * 年度结算
   * ============================================================ */
  function settle() {
    const g = this;
    const s = g.state;
    const snap = g.snapshot;
    const p = snap.params;
    const check = g.canSettle();
    if (!check.ok) return { ok: false, reason: check.reason };

    const age = s.age;
    const grid = g.currentGrid();
    const stage = snap.stages.find(x => age >= x.开始年龄 && age <= x.结束年龄);
    const tier = snap.tiers[s.pending.tierId];
    const market = snap.markets[grid.市场标记] || snap.markets.MKT_NEUTRAL;
    const alloc = s.pending.allocation;
    const buffs = g.buffs || DEFAULT_BUFFS;
    const npcFx = collectNpcEffects(snap, s);
    const npcGains = {};          // 本年度各 NPC 好感变化（含选项消耗）
    const npcTierUps = [];        // 本年度关系档位进阶
    const ledger = [];
    g._pendingRolls = [];
    let dicePressure = 0;
    const before = snapshotState(s);

    const addLedger = (label, value, kind) =>
      ledger.push({ label, value: roundMoney(value), kind: kind || '' });

    /* ---------- 1. 压力（年初，决定本年效率） ---------- */
    const actionCoeff = {};
    snap.actions.forEach(a => { actionCoeff[a.行动ID] = a.压力系数; });
    let pressureDelta = p.PRESSURE_BASE
      + actionCoeff.A01 * alloc.learn
      + actionCoeff.A02 * alloc.job
      + actionCoeff.A03 * alloc.side
      + actionCoeff.A04 * alloc.rest
      + actionCoeff.A05 * alloc.social;
    if (s.activeProject) pressureDelta += ENGINE_CONST.PROJECT_PRESSURE_PER_YEAR;
    pressureDelta += tier.压力变化 || 0;
    pressureDelta += market.压力变化 || 0;

    const chosenOptions = Object.keys(s.pending.eventChoices).map(evId =>
      snap.options[evId + '|' + s.pending.eventChoices[evId]]);
    chosenOptions.forEach(o => { pressureDelta += o.压力 || 0; });
    // 19.17：母亲等 NPC 压力年减；传家宝「正向压力减免」只作用于正向压力增量
    // 19.18：高压兜底档位（母亲·家人）只在年初压力已高于 PRESSURE_HIGH 时生效
    if (npcFx.pressureReduceHigh && s.pressure > p.PRESSURE_HIGH) pressureDelta -= npcFx.pressureReduceHigh;
    if (npcFx.pressureReduce) pressureDelta -= npcFx.pressureReduce;
    if (pressureDelta > 0 && buffs.pressureReduction > 0) {
      pressureDelta *= Math.max(0, 1 - buffs.pressureReduction);
    }

    s.pressure = clamp(s.pressure + pressureDelta, p.PRESSURE_MIN, p.PRESSURE_MAX);

    /* ---------- 2. 效率 ---------- */
    const eff = pressureEfficiency(s.pressure, p);

    /* ---------- 3. 学业 ---------- */
    let academicDelta = 0;
    chosenOptions.forEach(o => { academicDelta += o.学业 || 0; });
    if (age <= 21) {
      academicDelta += p.ACADEMIC_GAIN * alloc.learn * eff * stage.侧重系数 * (1 + buffs.learningRate);
    }
    academicDelta += npcFx.academicYear || 0;   // 19.17：林小满「学业互助」
    s.academic = clamp(s.academic + academicDelta, 0, p.ACADEMIC_MAX);

    /* ---------- 4. 人脉 & 沟通 ---------- */
    let networkDelta = 0, commDelta = 0;
    chosenOptions.forEach(o => {
      networkDelta += o.人脉增 || 0;
      networkDelta -= o.人脉消耗 || 0;
      commDelta += o.沟通 || 0;
    });
    if (alloc.social >= 0.05) {
      const sf = g.rng.uniform(ENGINE_CONST.SOCIAL_RANDOM_LO, ENGINE_CONST.SOCIAL_RANDOM_HI);
      const socialFactor = 1 + (tier.社交加成 || 0);
      networkDelta += p.SOCIAL_NETWORK_GAIN * (alloc.social / 0.10) * sf * eff * socialFactor * (1 + buffs.networkRate);
      commDelta += p.SOCIAL_COMM_GAIN * (alloc.social / 0.05) * socialFactor;
    }
    s.network = clamp(s.network + networkDelta, 0, p.SOCIAL_NETWORK_MAX);
    s.comm = clamp(s.comm + commDelta, 0, p.SKILL_MAX);

    /* ---------- 4b. NPC 好感主动消耗 + 年度成长（19.17） ---------- */
    chosenOptions.forEach(o => {
      if (!o.好感消耗) return;
      const parts = String(o.好感消耗).split(':');
      const nid = parts[0], amt = parseFloat(parts[1]) || 0;
      const npc = snap.npcs.find(n => n.NPCID === nid);
      const cur = s.npcFavor[nid] || 0;
      const next = (npc && npc.固定好感 != null) ? cur : clamp(cur - amt, 0, p.NPC_AFFECTION_MAX);
      s.npcFavor[nid] = next;
      npcGains[nid] = round2((npcGains[nid] || 0) + (next - cur));
      ledger.push({ label: '好感消耗：' + (npc ? npc.名称 : nid) + ' -' + amt, value: 0, kind: 'npc' });
    });
    if (alloc.social >= 0.05) {
      snap.npcs.forEach(npc => {
        if (npc.固定好感 != null) return;                 // 母亲固定 80 不增不减
        if (!npcActiveAt(snap, npc, age)) return;         // 只在 NPC 在册阶段成长
        const d = rollDice(g, 'D-SOCIAL', '好感·' + npc.名称, npc.NPCID);
        dicePressure += d.pressureChange;
        const cur = s.npcFavor[npc.NPCID] || 0;
        const baseGain = p.NPC_BASE_GAIN * (alloc.social / 0.10) * d.multiplier * eff *
          (1 + p.NPC_COMM_COEF * s.comm);
        let next;
        const rows = (snap.npcAffinity && snap.npcAffinity[npc.NPCID]) || [];
        const upper = rows.find(r => r.阈值 > cur);
        const hasTier = rows.some(r => cur >= r.阈值);
        if (d.point === 6 && !s.npcSixUsed[npc.NPCID] && upper && hasTier) {
          // D-SOCIAL 6 点：已入档后直接晋升下一档（每 NPC 仅一次）；未入档时按正常增量（1.5 倍骰倍率）
          s.npcSixUsed[npc.NPCID] = true;
          next = upper.阈值;
        } else {
          next = cur + baseGain;
        }
        next = clamp(next, 0, p.NPC_AFFECTION_MAX);
        s.npcFavor[npc.NPCID] = next;
        npcGains[npc.NPCID] = round2((npcGains[npc.NPCID] || 0) + (next - cur));
        const oldTier = npcTierAt(snap, npc.NPCID, cur);
        const newTier = npcTierAt(snap, npc.NPCID, next);
        if (newTier && (!oldTier || newTier.档位序号 !== oldTier.档位序号)) {
          npcTierUps.push({ id: npc.NPCID, name: npc.名称, tier: newTier.档位名, threshold: newTier.阈值 });
          ledger.push({ label: '关系进阶：' + npc.名称 + ' → ' + newTier.档位名, value: 0, kind: 'npc' });
        }
      });
    }

    /* ---------- 5. 创作 ---------- */
    let creationDelta = 0;
    chosenOptions.forEach(o => { creationDelta += o.创作 || 0; });
    creationDelta += p.CREATION_GAIN * (alloc.side / 0.10) *
      (s.activeProject ? 0.7 : 1);
    s.creation = clamp(s.creation + creationDelta, 0, p.SKILL_MAX);

    /* ---------- 6. 收入 ---------- */
    let income = 0;

    if (stage.零花钱 > 0) {
      income += stage.零花钱;
      addLedger('零花钱', stage.零花钱, 'income');
    }

    if (alloc.side >= 0.05 && !s.activeProject) {
      const base = age <= 21 ? p.SIDE_BASE_STUDENT : p.SIDE_BASE_ADULT;
      const dice = rollDice(g, 'D-EARN', '副业');
      dicePressure += dice.pressureChange;
      let sideIncome = base * (alloc.side / p.SIDE_RATIO_REF) *
        dice.multiplier * eff * (1 + 0.05 * (s.creation - 1)) * (1 + npcFx.sideBonus);
      sideIncome = Math.min(sideIncome, p.SIDE_CAP) * (market.收益修正 || 1);
      sideIncome = Math.min(sideIncome, p.SIDE_CAP);
      income += sideIncome;
      addLedger('副业收入（' + dice.point + ' 点）', sideIncome, 'income');
    }

    let promoHit = false;
    if (age >= 22) {
      if (age === 22) {
        s.salary = p.SALARY_BASE *
          (0.7 + clamp(s.academic, 0, p.ACADEMIC_MAX) / p.ACADEMIC_MAX);
      }
      const jobNorm = clamp(alloc.job / p.SALARY_JOB_REF, 0, p.SALARY_JOB_CAP);
      const wage = Math.min(s.salary * jobNorm * eff, s.salary * p.SALARY_INCOME_CAP);
      income += wage;
      addLedger('工资收入', wage, 'income');
      s.salary *= 1 + p.SALARY_GROWTH_BASE + p.SALARY_GROWTH_JOB * jobNorm * eff;
      if (p.PROMO_AGES.includes(age) && s.comm >= p.PROMO_COMM_REQ &&
        g.rng.next() < p.PROMO_BASE_PROB + p.PROMO_COMM_COEF * s.comm) {
        s.salary *= p.PROMO_RAISE;
        promoHit = true;
        ledger.push({ label: '晋升成功（薪资 ×' + p.PROMO_RAISE + '）', value: 0, kind: 'promo' });
      }
    }

    let optionCashCost = 0;
    chosenOptions.forEach(o => {
      let cashEffect = o.固定现金 || 0;
      if (o.骰组) {
        // 19.17：NPC 判定加成（陈老师升学推荐 / 周野内推）→ 骰点 +N，上限 6
        const bonus = npcFx.diceBonus[o.事件ID] || 0;
        const d = rollDice(g, o.骰组, o.事件ID + ' ' + o.选项ID, o.事件ID, bonus);
        dicePressure += d.pressureChange;
        cashEffect += (o.基准额 || 0) * d.multiplier;
        cashEffect = clamp(cashEffect, -p.EVENT_CAP, p.EVENT_CAP);
      }
      if (cashEffect !== 0) {
        income += cashEffect;
        addLedger('事件：' + o.选项文案, cashEffect, cashEffect >= 0 ? 'income' : 'expense');
      }
      optionCashCost += o.现金消耗 || 0;
    });

    /* ---------- 7. 项目生命周期 ---------- */
    chosenOptions.forEach(o => {
      if (o.解锁 && /^PROJ-T[123]$/.test(o.解锁) && !s.activeProject) {
        const tierRec = snap.projects[o.解锁.replace('PROJ-', '')];
        s.activeProject = { tier: tierRec, yearsLeft: tierRec.持续年数, capital: tierRec.启动本金 };
        s.tokens.add(o.解锁);
        ledger.push({ label: '启动项目：' + tierRec.名称, value: 0, kind: 'project' });
      }
      if (o.解锁) s.tokens.add(o.解锁);
    });

    if (s.activeProject) {
      const proj = s.activeProject;
      proj.yearsLeft -= 1;
      if (proj.yearsLeft <= 0) {
        const prep = clamp(
          p.PREP_BASE + p.PREP_CREATION * s.creation + p.PREP_NETWORK * s.network +
          p.PREP_SIDE * (alloc.side - proj.tier.最低副业占比) + p.PREP_COMM * s.comm +
          npcFx.prepBonus,
          p.PREP_MIN, p.PREP_MAX);
        // 19.17：生意经「项目成功率乘区」= ×(1+成功率加成)
        let prob = clamp(proj.tier.基础成功率 * prep * (1 + buffs.projectSuccessRate),
          p.PROJECT_PROB_MIN, p.PROJECT_PROB_MAX);
        prob += (market.项目成功率修正 || 0);
        prob = clamp(prob, p.PROJECT_PROB_MIN, p.PROJECT_PROB_MAX);
        prob *= 1 - p.PRESSURE_PROB_PENALTY *
          Math.max(0, (s.pressure - p.PRESSURE_HIGH) / (p.PRESSURE_MAX - p.PRESSURE_HIGH));

        if (g.rng.next() < prob) {
          const d = rollDice(g, 'D-EARN', proj.tier.名称 + ' 退出');
          dicePressure += d.pressureChange;
          // 19.17：商业眼光「退出收益加成」，先乘后封硬顶
          let payout = g.rng.uniform(proj.tier.收益下限, proj.tier.收益上限) *
            d.multiplier * prep * (market.收益修正 || 1) * (1 + buffs.exitRevenueRate);
          payout = Math.min(payout, p.EXIT_CAP);
          income += payout;
          addLedger(proj.tier.名称 + ' 成功退出（' + d.point + ' 点）', payout, 'income');
        } else {
          s.cash += proj.capital;
          addLedger(proj.tier.名称 + ' 失败（保本返还）', proj.capital, 'refund');
          s.pressure = clamp(s.pressure + ENGINE_CONST.PROJECT_FAIL_PRESSURE,
            p.PRESSURE_MIN, p.PRESSURE_MAX);
          // 19.17：苏晴「深度合作」失败冷却 -N 年（不低于 0）
          s.cooldownUntil = age + Math.max(0, proj.tier.冷却年 - npcFx.cooldownReduce);
          ledger.push({ label: '进入冷却（至 ' + s.cooldownUntil + ' 岁）', value: 0, kind: 'cooldown' });
        }
        s.activeProject = null;
      }
    }

    /* ---------- 8. 骰子压力统一入账（不影响本年效率与项目概率） ---------- */
    if (dicePressure !== 0) {
      s.pressure = clamp(s.pressure + dicePressure, p.PRESSURE_MIN, p.PRESSURE_MAX);
    }

    /* ---------- 9. 账单 ---------- */
    const inflFactor = Math.pow(1 + p.INFLATION, age - p.START_AGE);
    const baseBill = stage.基础账单 * inflFactor * tier.账单系数;
    let keyBill = 0;
    if (grid.关键账单) {
      const billRec = snap.bills.find(b => b.账单ID === grid.关键账单);
      keyBill = billRec.金额 * inflFactor;
      s.pressure = clamp(s.pressure + (billRec.压力变化 || 0), p.PRESSURE_MIN, p.PRESSURE_MAX);
      addLedger('关键账单：' + (billRec.备注 || billRec.账单ID), -keyBill, 'expense');
    }
    addLedger('基础账单（' + tier.名称 + '）', -baseBill, 'expense');
    const totalBill = baseBill + keyBill;

    /* ---------- 10. 现金 / 负债 ---------- */
    if (optionCashCost > 0) addLedger('选项现金消耗', -optionCashCost, 'expense');
    let available = s.cash + income - totalBill - optionCashCost;
    if (available >= 0) {
      if (s.debt > 0) {
        const repay = Math.min(s.debt, available);
        s.debt -= repay;
        available -= repay;
        if (repay > 0) addLedger('偿还负债', -repay, 'debt');
      }
      s.cash = available;
    } else {
      s.debt += -available;
      s.cash = 0;
      addLedger('新增负债', -available, 'debt');
    }
    if (s.debt > 0) {
      const interest = s.debt * p.DEBT_RATE;
      s.debt += interest;
      addLedger('负债利息（' + Math.round(p.DEBT_RATE * 100) + '%）', interest, 'debt');
    }

    const net = s.cash - s.debt;

    /* ---------- 11. 目标判定 ---------- */
    const newlyAchieved = [];
    snap.goals.forEach(goal => {
      if (!s.goalsAchieved.has(goal.目标ID) && evaluateGoal(goal, g)) {
        s.goalsAchieved.add(goal.目标ID);
        newlyAchieved.push(goal);
      }
    });

    /* ---------- 12. 图鉴 ---------- */
    checkEventCodex(g);

    /* ---------- 13. 年度记录 ---------- */
    const yearRecord = {
      age,
      stage: stage.名称,
      gridType: grid.格类型,
      market: market.市场标记,
      allocation: Object.assign({}, alloc),
      tierId: s.pending.tierId,
      pressure: round2(s.pressure),
      efficiency: round2(eff),
      academic: round2(s.academic),
      network: round2(s.network),
      comm: round2(s.comm),
      creation: round2(s.creation),
      income: roundMoney(income),
      bills: roundMoney(totalBill),
      optionCashCost: roundMoney(optionCashCost),
      cash: roundMoney(s.cash),
      debt: roundMoney(s.debt),
      net: roundMoney(net),
      promoHit,
      activeProject: s.activeProject ? s.activeProject.tier.档位 : null,
      rolls: pendingRolls(g).map(r => Object.assign({}, r)),
      ledger,
      npcGains,
      npcTierUps,
      newlyAchieved: newlyAchieved.map(x => x.目标ID),
    };
    s.years.push(yearRecord);

    /* ---------- 14. 推进 / 退休 ---------- */
    s.ageIndex += 1;
    let ending = null;
    if (s.ageIndex >= snap.grids.length) {
      s.finished = true;
      ending = resolveEnding(g);
      // 19.17 修复：s.finished 置位后再判定一次图鉴，确保 C-NPC-06「任意一代退休」可解锁
      checkEventCodex(g);
      ending.codexUnlocked = Array.from(s.codexUnlocked);
    } else {
      s.age = snap.grids[s.ageIndex].年龄;
      s.pending.eventChoices = {};
      s.pending.allocation = { learn: 0, job: 0, side: 0, rest: 0, social: 0 };
    }

    return {
      ok: true,
      year: yearRecord,
      ledger,
      rolls: yearRecord.rolls,
      newlyAchieved,
      ending,
      stateDiff: diffState(before, s),
      finished: s.finished,
    };
  }

  /* ---------- 掷骰：点数/倍率/压力均来自 dice_outcome 配置 ---------- */
  function rollDice(g, group, label, eventId, bonus) {
    const raw = g.rng.randint(1, 6);
    const point = clamp(raw + (bonus || 0), 1, 6);
    const row = g.snapshot.dice[group + '|' + point];
    const rec = {
      group, point, rawPoint: raw, bonus: bonus || 0,
      eventId: eventId || null,
      multiplier: row.收益倍率,
      pressureChange: row.压力变化 || 0,
      label: label || group,
    };
    pendingRolls(g).push(rec);
    return rec;
  }
  function pendingRolls(g) {
    if (!g._pendingRolls) g._pendingRolls = [];
    return g._pendingRolls;
  }

  /* ============================================================
   * 目标解析（覆盖 goal.csv 全部已出现语法）
   * ============================================================ */
  function evaluateGoal(goal, g) {
    const s = g.state;
    const p = g.snapshot.params;
    const win = String(goal.年龄窗 || '');
    const rangeMatch = win.match(/(\d+)\s*[-–]\s*(\d+)/);
    if (rangeMatch) {
      if (s.age < parseInt(rangeMatch[1]) || s.age > parseInt(rangeMatch[2])) return false;
    } else if (/^\d+$/.test(win) && s.age !== parseInt(win)) return false;

    const text = String(goal.阈值 || '').trim();
    if (text === 'RETIRE_AGE') return s.age === p.RETIRE_AGE;

    // 裸数值阈值：指标名取自 goal.指标 列（如 学业值 20 / 现金里程碑 1000000）
    if (/^[0-9]+(?:\.[0-9]+)?$/.test(text)) {
      const indicatorMap = { '学业值': 'academic', '现金里程碑': 'cash', '净资产里程碑': 'net' };
      const key = indicatorMap[String(goal.指标 || '').trim()];
      if (!key) {
        s.warnings.push('裸数值阈值缺少可识别指标：' + goal.目标ID);
        return false;
      }
      const actual = key === 'net' ? s.cash - s.debt : s[key];
      return actual >= parseFloat(text);
    }

    const cont = text.match(/连续\s*(\d+)\s*年\s*(副业|打工|学习|社交)\s*[≥>]\s*(\d+)\s*%/);
    if (cont) {
      const n = parseInt(cont[1]);
      const keyMap = { 副业: 'side', 打工: 'job', 学习: 'learn', 社交: 'social' };
      const key = keyMap[cont[2]];
      const threshold = parseInt(cont[3]) / 100;
      const hist = s.years.slice(-(n - 1));
      if (hist.length < n - 1) return false;
      const values = hist.map(y => y.allocation[key]).concat(s.pending.allocation[key]);
      return values.every(v => v >= threshold);
    }

    const isOr = text.includes('或');
    const parts = text.split(/且|或/).map(x => x.trim());
    const results = parts.map(part => evalGoalClause(part, g));
    return isOr ? results.some(Boolean) : results.every(Boolean);
  }

  function evalGoalClause(part, g) {
    const s = g.state;
    const diceM = part.match(/^(D-[A-Z]+)\s*(≥|>)\s*(\d)$/);
    if (diceM) {
      const group = diceM[1];
      const need = parseInt(diceM[3]);
      const allRolls = [];
      s.years.forEach(y => y.rolls.forEach(r => allRolls.push(r)));
      pendingRolls(g).forEach(r => allRolls.push(r));
      return allRolls.some(r => r.group === group &&
        (diceM[2] === '≥' ? r.point >= need : r.point > need));
    }
    const m = part.match(METRIC_RE);
    if (m) {
      let expected = parseFloat(m[3]);
      if (m[4] === '%') expected /= 100;
      const key = METRIC_NAMES[m[1]];
      let actual;
      if (key === 'job' || key === 'side') actual = s.pending.allocation[key];
      else if (key === 'net') actual = s.cash - s.debt;
      else actual = s[key];
      return compare(actual, m[2], expected);
    }
    s.warnings.push('目标子句无法解析，默认不达成：' + part);
    return false;
  }

  /* ============================================================
   * 事件类图鉴（条件为自由文本，按 codex 目标 ID 做规则映射）
   * ============================================================ */
  function checkEventCodex(g) {
    const s = g.state;
    const unlock = (id) => {
      if (g.snapshot.codex.find(c => c.target_id === id)) s.codexUnlocked.add(id);
    };
    const allRolls = [];
    s.years.forEach(y => y.rolls.forEach(r => allRolls.push(r)));
    pendingRolls(g).forEach(r => allRolls.push(r));

    // C-EVENT-01 高考逆袭：S-EXAM-03 判定 6 点
    if (allRolls.some(r => r.eventId === 'S-EXAM-03' && r.point === 6)) unlock('C-EVENT-01');
    // C-EVENT-02 校园创业第一桶金：S-STARTUP-01 判定 ≥5 点
    if (allRolls.some(r => r.eventId === 'S-STARTUP-01' && r.point >= 5)) unlock('C-EVENT-02');
    // C-EVENT-03 引荐贵人：S-NPC-01 判定 ≥4 点
    if (allRolls.some(r => r.eventId === 'S-NPC-01' && r.point >= 4)) unlock('C-EVENT-03');
    // C-EVENT-04 平稳退休：S-RETIRE-01 选 A
    if (s.pending.eventChoices['S-RETIRE-01'] === 'A') unlock('C-EVENT-04');
    // C-EVENT-05 家族档案：S-LEGACY-01 选 A
    if (s.pending.eventChoices['S-LEGACY-01'] === 'A') unlock('C-EVENT-05');

    // 19.17：C-NPC-01..05 按 codex 解锁条件「NPC-XX 好感达 N」逐条判定
    g.snapshot.codex.forEach(c => {
      if (c.分类 !== '人物') return;
      const m = String(c.解锁条件 || '').match(/^(NPC-\d+)\s*好感达\s*(\d+)/);
      if (m && (s.npcFavor[m[1]] || 0) >= parseFloat(m[2])) unlock(c.target_id);
    });

    // C-NPC-06 家人·母亲：任意一代退休
    if (s.finished) unlock('C-NPC-06');
  }

  /* ============================================================
   * 退休结局：按 E-ENDING 的区间条件（万/亿中文单位）匹配
   * ============================================================ */
  function parseChineseAmount(num, unit) {
    const v = parseFloat(num);
    return v * (unit === '亿' ? 1e8 : 1e4);
  }

  function endingConditionMatches(condition, net) {
    // 正向：净资产 ≥ 2 亿 / 退休净资产 < 500 万
    const fwd = [...condition.matchAll(
      /(?:退休)?净资产\s*(≥|≤|>|<)\s*([0-9]+(?:\.[0-9]+)?)\s*(万|亿)/g)];
    // 反向：500 万 ≤ 净资产 < 2000 万
    const rev = [...condition.matchAll(
      /([0-9]+(?:\.[0-9]+)?)\s*(万|亿)\s*(≥|≤|>|<)\s*(?:退休)?净资产/g)];
    const checks = [];
    fwd.forEach(m => checks.push([net, m[1], parseChineseAmount(m[2], m[3])]));
    rev.forEach(m => {
      // 反转运算符语义：A ≤ 净资产 等价于 净资产 ≥ A
      const opMap = { '≥': '≤', '≤': '≥', '>': '<', '<': '>' };
      checks.push([net, opMap[m[3]], parseChineseAmount(m[1], m[2])]);
    });
    if (!checks.length) return false;
    return checks.every(c => compare(c[0], c[1], c[2]));
  }

  function resolveEnding(g) {
    const s = g.state;
    const net = s.cash - s.debt;
    const endings = g.snapshot.codex.filter(c => /^E-ENDING-/.test(c.target_id));
    let picked = null;
    for (const c of endings) {
      if (endingConditionMatches(String(c.解锁条件 || ''), net)) { picked = c; break; }
    }
    if (!picked) picked = endings[0];
    s.codexUnlocked.add(picked.target_id);
    return {
      id: picked.target_id,
      name: picked.名称,
      condition: picked.解锁条件,
      net: roundMoney(net),
      cash: roundMoney(s.cash),
      debt: roundMoney(s.debt),
      goalsAchieved: Array.from(s.goalsAchieved),
      codexUnlocked: Array.from(s.codexUnlocked),
      npcFavor: Object.assign({}, s.npcFavor),
    };
  }

  function snapshotState(s) {
    return {
      cash: s.cash, debt: s.debt, pressure: s.pressure, academic: s.academic,
      network: s.network, comm: s.comm, creation: s.creation, salary: s.salary,
    };
  }
  function diffState(before, s) {
    const after = snapshotState(s);
    const d = {};
    Object.keys(after).forEach(k => { d[k] = round2(after[k] - before[k]); });
    return d;
  }

  return { createGame, createRng, pressureEfficiency, clamp, npcActiveAt, npcTierAt };
});
