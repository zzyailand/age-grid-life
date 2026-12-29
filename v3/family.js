/* ============================================================
 * 年龄走格人生模拟 · 家族跨代编排 V3.1（19.17 CORE-17）
 * 纯逻辑模块（无 DOM 依赖），浏览器与 Node 均可运行。
 *
 * 口径（对齐 PRD 11 章 / 附录 A.4 / V0.4 三代模型）：
 *   - 一个家族最多 3 代（param.FAMILY_MAX_GEN），每代 6→60 岁玩到退休；
 *   - 第二、三代不继承现金/负债/人脉/技能/NPC 关系，仅继承增益传家宝；
 *   - 传家宝只在 GEN_2/GEN_3 生效；第一代与新家族第一代 buff 恒为 0；
 *   - 每代退休按净资产对门槛 [2000万, 8000万, 2亿] 抽 1/2/3 次，
 *     每次在 5 件传家宝中等概率 +1 级（同类上限 max_level）；
 *   - 任一代退休净资产 ≥ 1 亿 → 家族榜资格；仅第一代破亿 → 公平榜资格；
 *   - 第三代退休后按三代退休净资产总和正式结算 + 六段段位；
 *   - 开启新家族：传家宝等级/财富/本次家族历史清空；账号图鉴与结局永久保留。
 * ============================================================ */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(root, true);
  else root.AgeGridFamily = factory(root, false);
})(typeof self !== 'undefined' ? self : this, function (root, isNode) {
  'use strict';

  function engineLib() {
    if (isNode) return require('./engine.js');
    return root.AgeGridEngine;
  }
  function collectionLib() {
    if (isNode) return require('./collection.js');
    return root.AgeGridCollection;
  }

  const TIER_NAMES = ['青铜·起步', '白银·小康', '黄金·兴旺', '铂金·名门', '钻石·望族', '大师·传奇'];
  const STAT_KEY_TO_BUFF = {
    initial_academic: 'initialAcademic',
    learning_efficiency_rate: 'learningRate',
    relation_gain_rate: 'networkRate',
    project_success_rate: 'projectSuccessRate',
    positive_pressure_reduction_rate: 'pressureReduction',
    exit_revenue_rate: 'exitRevenueRate',
  };

  function makeRng(seed) {
    let a = seed >>> 0;
    function next() {
      a |= 0;
      a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    }
    return { next, randInt: (n) => Math.floor(next() * n) };
  }

  function genSeed(seed, familyNo, generation) {
    return ((seed >>> 0) + (familyNo - 1) * 100003 + (generation - 1) * 7919) >>> 0;
  }
  function drawSeed(seed, familyNo, generation) {
    return (((seed >>> 0) * 31) + familyNo * 7919 + generation * 104729) >>> 0;
  }

  /** 传家宝等级 → 引擎 buff 汇总（只累计 GEN_2/GEN_3 可用传家宝） */
  function buildBuffs(snapshot, levels) {
    const buffs = {
      initialAcademic: 0, learningRate: 0, networkRate: 0,
      projectSuccessRate: 0, pressureReduction: 0, exitRevenueRate: 0,
    };
    const defsById = {};
    (snapshot.heirloomDefs || []).forEach(d => { defsById[d.id] = d; });
    (snapshot.heirloomEffects || []).forEach(e => {
      const level = levels[e.heirloomId] || 0;
      if (!level) return;
      const def = defsById[e.heirloomId];
      if (def && def.applicableGenerations && def.applicableGenerations.length) {
        // 传家宝只允许 GEN_2 / GEN_3 生效（GEN_1 不装备）
        if (def.applicableGenerations.indexOf('GEN_2') === -1 && def.applicableGenerations.indexOf('GEN_3') === -1) return;
      }
      const key = STAT_KEY_TO_BUFF[e.statKey];
      if (!key) return;
      if (e.calcMode === 'ADD_FLAT' || e.calcMode === 'ADD_RATE') {
        buffs[key] += e.valuePerLevel * level;
      }
    });
    return buffs;
  }

  /** 按上一代退休净资产抽取传家宝（1/2/3 次，每次等概率 +1 级） */
  function drawHeirlooms(snapshot, net, rng) {
    const defs = snapshot.heirloomDefs || [];
    if (!defs.length) return [];
    const th = defs[0].thresholds || [];
    let n = 0;
    if (th.length >= 3 && net >= th[2]) n = 3;
    else if (th.length >= 2 && net >= th[1]) n = 2;
    else if (th.length >= 1 && net >= th[0]) n = 1;
    const picked = [];
    for (let i = 0; i < n; i++) picked.push(defs[rng.randInt(defs.length)]);
    return picked;
  }

  function tierOf(snapshot, total) {
    const th = (snapshot.params && snapshot.params.FAMILY_TIER_THRESHOLDS) || [];
    let idx = 0;
    for (const t of th) { if (total >= t) idx += 1; }
    return TIER_NAMES[Math.min(idx, TIER_NAMES.length - 1)];
  }

  function createFamily(snapshot, opts) {
    opts = opts || {};
    const Engine = engineLib();
    const seed = opts.seed != null ? opts.seed : 20260601;
    const maxGen = (snapshot.params && snapshot.params.FAMILY_MAX_GEN) || 3;
    const defs = snapshot.heirloomDefs || [];
    const initialLevels = () => { const l = {}; defs.forEach(d => { l[d.id] = 0; }); return l; };

    const state = {
      seed,
      familyNo: 1,
      generation: 1,
      maxGen,
      heirloomLevels: initialLevels(),   // 当前家族功能性传家宝等级（仅二代及以后生效）
      heirloomEverMax: {},               // 本家族历代最高等级（归档展示）
      draws: [],                         // 本次世代结算得到的传家宝
      history: [],                       // 各代结算记录
      familyTotal: 0,
      familyQualified: false,            // 任一代 ≥ 1 亿
      fairQualified: false,              // 仅第一代 ≥ 1 亿
      archivedFamilies: [],              // 账号级已完成家族档案
      accountCodex: {},                  // 账号级图鉴/结局（永久保留）
      phase: 'playing',                  // playing | genEnded | familyEnded
      lastReport: null,
    };
    let game = null;
    const collection = collectionLib().createAccount(snapshot); // 19.19 账号级收藏闭环

    function startGeneration() {
      collection.setFamilyNo(state.familyNo);
      // 第一代（含新家族第一代）不装备传家宝；二三代按当前等级生效
      const buffs = state.generation >= 2 ? buildBuffs(snapshot, state.heirloomLevels) : {};
      game = Engine.createGame(snapshot, {
        seed: genSeed(seed, state.familyNo, state.generation),
        buffs,
        generation: state.generation,
      });
      state.phase = 'playing';
    }

    function absorbCodex() {
      const newIds = [];
      if (!game) return newIds;
      game.state.codexUnlocked.forEach(id => {
        if (!state.accountCodex[id]) {
          const row = snapshot.codex.find(c => c.target_id === id);
          state.accountCodex[id] = {
            id, name: row ? row.名称 : id, category: row ? row.分类 : '',
            scope: row ? row.归属 : '', firstFamily: state.familyNo, firstGeneration: state.generation,
          };
          newIds.push(id);
        }
      });
      return newIds;
    }

    function onGenerationEnd() {
      if (!game || !game.state.finished) return null;
      if (state.phase !== 'playing') return state.lastReport;
      const s = game.state;
      const net = Math.round(s.cash - s.debt);
      const endingId = Array.from(s.codexUnlocked).find(x => /^E-ENDING-/.test(x)) || null;
      const endingRow = snapshot.codex.find(c => c.target_id === endingId);
      const newCodex = absorbCodex();
      const TARGET = snapshot.params.TARGET_NET_WORTH;
      const qualifiedThisGen = net >= TARGET;

      state.history.push({
        generation: state.generation, net, endingId,
        endingName: endingRow ? endingRow.名称 : '', qualified: qualifiedThisGen,
        goals: Array.from(s.goalsAchieved),
        npcFavor: Object.assign({}, s.npcFavor),
      });
      state.familyTotal += net;
      if (qualifiedThisGen) state.familyQualified = true;
      if (state.generation === 1 && qualifiedThisGen) state.fairQualified = true;

      // 传家宝抽取：按本代退休净资产对门槛决定抽 1/2/3 次；仅在还有下一代时结算
      let draws = [];
      if (state.generation < maxGen) {
        const rng = makeRng(drawSeed(seed, state.familyNo, state.generation));
        const picked = drawHeirlooms(snapshot, net, rng);
        picked.forEach(d => {
          const next = Math.min(d.maxLevel, (state.heirloomLevels[d.id] || 0) + 1);
          state.heirloomLevels[d.id] = next;
          state.heirloomEverMax[d.id] = Math.max(state.heirloomEverMax[d.id] || 0, next);
        });
        draws = picked.map(d => ({
          id: d.id, name: d.name, level: state.heirloomLevels[d.id], codexId: d.codexId,
        }));
        // rule_codex_first_acquire：首次获得立即解锁图鉴，不等待三代结束
        draws.forEach(d => {
          if (d.level >= 1) {
            const row = snapshot.codex.find(c => c.heirloom_id === d.id);
            const cid = row ? row.target_id : d.codexId;
            if (cid && !state.accountCodex[cid]) {
              state.accountCodex[cid] = {
                id: cid, name: d.name, category: '传家宝', scope: '家族',
                firstFamily: state.familyNo, firstGeneration: state.generation + 1,
              };
              newCodex.push(cid);
            }
          }
        });
      }
      state.draws = draws;

      const isLast = state.generation >= maxGen;
      let familySummary = null;
      let collectionSettle = null;
      if (isLast) {
        state.phase = 'familyEnded';
        // 19.19：家族三代结算 → 发放收藏点数（外观图鉴/重复转化/满级溢出/资格纪念/200 上限）
        collectionSettle = collection.settleFamily({
          familyNo: state.familyNo,
          total: state.familyTotal,
          heirloomEverMax: state.heirloomEverMax,
          familyQualified: state.familyQualified,
          fairQualified: state.fairQualified,
        });
        collectionSettle.collectionScore = collection.score(state.accountCodex).score;
        familySummary = {
          familyNo: state.familyNo,
          total: state.familyTotal,
          tier: tierOf(snapshot, state.familyTotal),
          familyQualified: state.familyQualified,
          fairQualified: state.fairQualified,
          generations: state.history.map(h => ({
            generation: h.generation, net: h.net, endingName: h.endingName, qualified: h.qualified,
          })),
          archivedHeirlooms: defs
            .map(d => ({ id: d.id, name: d.name, level: state.heirloomEverMax[d.id] || 0 }))
            .filter(x => x.level > 0),
          collection: collectionSettle,
          collectionPoints: collection.state.points,
          shopUnlocked: collection.shopUnlocked(),
        };
        state.archivedFamilies.push(familySummary);
      } else {
        state.phase = 'genEnded';
      }

      state.lastReport = {
        generation: state.generation, maxGen, net, endingId,
        endingName: endingRow ? endingRow.名称 : '',
        qualifiedThisGen, familyTotal: state.familyTotal,
        familyQualified: state.familyQualified, fairQualified: state.fairQualified,
        draws, newCodex, isLast, familySummary, collectionSettle,
      };
      return state.lastReport;
    }

    function startNextGeneration() {
      if (state.phase !== 'genEnded') return null;
      state.generation += 1;
      startGeneration();
      return game;
    }

    /** 开启全新家族：功能传家宝/财富/本家族历史清空；账号图鉴保留 */
    function startNewFamily() {
      if (state.phase !== 'familyEnded') return null;
      state.familyNo += 1;
      state.generation = 1;
      state.heirloomLevels = initialLevels();
      state.heirloomEverMax = {};
      state.draws = [];
      state.history = [];
      state.familyTotal = 0;
      state.familyQualified = false;
      state.fairQualified = false;
      state.lastReport = null;
      startGeneration();
      return game;
    }

    startGeneration();

    return {
      get game() { return game; },
      state,
      onGenerationEnd,
      startNextGeneration,
      startNewFamily,
      tierOf: (total) => tierOf(snapshot, total == null ? state.familyTotal : total),
      summary: () => ({
        familyNo: state.familyNo, generation: state.generation, maxGen,
        familyTotal: state.familyTotal, familyQualified: state.familyQualified,
        fairQualified: state.fairQualified, phase: state.phase,
        heirlooms: defs.map(d => ({
          id: d.id, name: d.name, level: state.heirloomLevels[d.id] || 0, maxLevel: d.maxLevel,
        })),
        tier: state.phase === 'familyEnded' ? tierOf(snapshot, state.familyTotal) : null,
        collectionPoints: collection.state.points,
        shopUnlocked: collection.shopUnlocked(),
        collectionScore: collection.score(state.accountCodex).score,
        familiesSettled: collection.state.familiesSettled,
      }),
      buffs: () => buildBuffs(snapshot, state.generation >= 2 ? state.heirloomLevels : {}),
      accountCodexIds: () => Object.keys(state.accountCodex),
      collection,
      collectionScore: () => collection.score(state.accountCodex),
    };
  }

  return { createFamily, buildBuffs, drawHeirlooms, tierOf, TIER_NAMES };
});