/* ============================================================
 * V3 引擎无头测试（Node）
 * 对照 acceptance_case.csv 的 CORE-01..21 逐条验证
 * （CORE-17/20/21 为跨代家族流程，经 family.js 验证；19.17 起覆盖）
 *
 * 运行：node v3/test_engine.js
 * ============================================================ */
const fs = require('fs');
const path = require('path');
const AgeGridEngine = require('./engine.js');
const AgeGridFamily = require('./family.js');
const AgeGridCollection = require('./collection.js');
const snapshot = JSON.parse(fs.readFileSync(path.join(__dirname, 'snapshot.json'), 'utf-8'));

let pass = 0, fail = 0;
const failures = [];
function assert(cond, name, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name); }
  else { fail++; failures.push(name + (detail ? ' :: ' + detail : '')); console.log('  ✗ ' + name + (detail ? ' :: ' + detail : '')); }
}
function approx(a, b, tol) { return Math.abs(a - b) <= (tol || 1); }

function newGame(seed) { return AgeGridEngine.createGame(snapshot, { seed: seed || 20260601 }); }

function gotoAge(game, age) {
  const idx = snapshot.grids.findIndex(g => g.年龄 === age);
  game.state.ageIndex = idx;
  game.state.age = age;
  game.state.pending.eventChoices = {};
  game.state.pending.allocation = { learn: 0, job: 0, side: 0, rest: 0, social: 0 };
  return game;
}

/* 自动回答当前格全部事件：选第一个可用选项 */
function autoAnswer(game) {
  game.currentEvents().forEach(ev => {
    const ids = Object.keys(snapshot.options)
      .filter(k => k.startsWith(ev.事件ID + '|')).sort();
    for (const k of ids) {
      const optId = k.split('|')[1];
      const r = game.chooseOption(ev.事件ID, optId);
      if (r.ok) break;
    }
  });
}
function setAlloc(game, a) {
  Object.keys(a).forEach(k => game.setAllocation(k, a[k]));
}
const studentAlloc = { learn: .60, job: 0, side: .15, rest: .10, social: .15 };
const adultAlloc = { learn: 0, job: .50, side: .20, rest: .15, social: .15 };

/* 自动打完一整局 */
function fullRun(seed) {
  const game = newGame(seed);
  while (!game.state.finished) {
    autoAnswer(game);
    setAlloc(game, game.state.age <= 21 ? studentAlloc : adultAlloc);
    const r = game.settle();
    if (!r.ok) throw new Error('自动对局结算失败：' + r.reason);
  }
  return game;
}

console.log('\n== CORE-01 连续 55 格、7 阶段 ==');
{
  const g = fullRun(7001);
  const ages = g.state.years.map(y => y.age);
  assert(ages.length === 55, '履历共 55 年', String(ages.length));
  let contiguous = ages.every((a, i) => a === 6 + i);
  assert(contiguous, '年龄 6→60 连续无跳格');
  const stages = new Set(g.state.years.map(y => y.stage));
  assert(stages.size === 7, '阶段切换 7 次', Array.from(stages).join('/'));
  assert(g.state.warnings.length === 0, '整局无解析告警', g.state.warnings.join(' | '));
}

console.log('\n== CORE-02 极端分配 100% 额外休息可提交 ==');
{
  const g = newGame();
  autoAnswer(g);
  setAlloc(g, { learn: 0, job: 0, side: 0, rest: 1, social: 0 });
  assert(g.canSettle().ok, '100% 休息通过校验');
  assert(g.settle().ok, '结算成功');
}

console.log('\n== CORE-03 总和 95% 禁止提交 ==');
{
  const g = gotoAge(newGame(), 7);   // 普通格无事件，隔离事件校验
  setAlloc(g, { learn: .60, job: 0, side: .15, rest: .10, social: .10 });
  const chk = g.canSettle();
  assert(!chk.ok && chk.reason.includes('95'), '拦截并提示 95%', chk.reason);
  assert(g.settle().ok === false, 'settle 拒绝执行');
}

console.log('\n== CORE-04 压力 40 + 100% 学习：效率 1.0 ==');
{
  const g = gotoAge(newGame(), 7);
  g.state.pressure = 40;
  setAlloc(g, { learn: 1, job: 0, side: 0, rest: 0, social: 0 });
  assert(approx(g.efficiency(), 1), '压力 40 效率 1.0');
  g.settle();
  // 压力变化：-12 + 18 = +6 → 46；19.18 起母亲为「高压兜底」（年初压力 >70 才 -2），40 不触发
  assert(approx(g.state.pressure, 46, 0.01), '压力结算为 46（年初 40 未触发母亲高压兜底）', String(g.state.pressure));
}

console.log('\n== CORE-05 满压力 0.30 底效、不结束人生 ==');
{
  const g = gotoAge(newGame(), 7);
  g.state.pressure = 100;
  setAlloc(g, { learn: 0, job: 1, side: 0, rest: 0, social: 0 });
  assert(approx(g.efficiency(), 0.3, 0.001), '满压力效率 0.30', String(g.efficiency()));
  const r = g.settle();
  assert(r.ok && !g.state.finished, '正常结算且人生不结束');
}

console.log('\n== CORE-06 现金不足转负债 ==');
{
  const g = gotoAge(newGame(), 7);
  g.state.cash = 0;
  setAlloc(g, { learn: 0, job: 0, side: 0, rest: 1, social: 0 });
  g.settle();
  assert(g.state.cash === 0 && g.state.debt > 0, '形成负债、现金归 0',
    'debt=' + g.state.debt);
}

console.log('\n== CORE-07 先还款再按剩余本金 8% 计息 ==');
{
  const g = gotoAge(newGame(), 7);
  g.state.cash = 50000;
  g.state.debt = 100000;
  setAlloc(g, { learn: 0, job: 0, side: 0, rest: 1, social: 0 });
  const r = g.settle();
  const labels = r.ledger.map(l => l.label);
  assert(labels.some(x => x.includes('偿还负债')), '存在还款条目');
  assert(labels.some(x => x.includes('负债利息')), '存在利息条目');
  // 7 岁通胀后账单 8160，可用 42840，剩余本金 57160，利息 8%
  assert(approx(g.state.debt, 57160 * 1.08, 5), '利息基于剩余本金',
    String(g.state.debt));
}

console.log('\n== CORE-08 22 岁学业 80：起薪 93000，工资 ≤ 薪资×1.5 ==');
{
  const g = gotoAge(newGame(), 22);
  g.state.academic = 80;
  autoAnswer(g);
  setAlloc(g, { learn: 0, job: .60, side: 0, rest: .25, social: .15 });
  const r = g.settle();
  // 起薪 93000；当年工资 = 起薪 × job归一(1) × eff ≈ 93000
  const wage = r.ledger.find(l => l.label === '工资收入');
  assert(wage && approx(wage.value, 93000, 50), '起薪基数 93000', String(wage && wage.value));
  assert(wage && wage.value <= 139500 && wage.value > 0, '工资不超薪资 1.5 倍',
    String(wage && wage.value));
}

console.log('\n== CORE-09 副业 6 点收益与 26 万封顶 ==');
{
  const g = gotoAge(newGame(), 7);
  g.rng.randint = () => 6;
  setAlloc(g, { learn: 0, job: 0, side: .15, rest: .85, social: 0 });
  let r = g.settle();
  let side = r.ledger.find(l => l.label.includes('副业收入'));
  // 创作先结算到 1.375，副业因子 1.01875：28000 × 1.01875 = 28525
  assert(approx(side.value, 28525, 1), '学生副业 6 点 = 28525', String(side.value));

  const g2 = gotoAge(newGame(), 23);
  g2.rng.randint = () => 6;
  setAlloc(g2, { learn: 0, job: 0, side: 1, rest: 0, social: 0 });
  r = g2.settle();
  side = r.ledger.find(l => l.label.includes('副业收入'));
  assert(side.value === 260000, '成年满副业触发 26 万封顶', String(side.value));
}

console.log('\n== CORE-10 机会骰 1 点：收益 0、不额外扣款 ==');
{
  const g = gotoAge(newGame(), 20);
  g.rng.randint = () => 1;
  autoAnswer(g); // S-STARTUP-01 A 含 D-OPP 与 3000 成本
  setAlloc(g, { learn: 0, job: 0, side: .15, rest: .70, social: .15 });
  const r = g.settle();
  const evt = r.ledger.find(l => l.label.startsWith('事件：'));
  assert(!evt || evt.value === 0, '骰子奖励为 0', evt && String(evt.value));
  const negEvents = r.ledger.filter(l => l.kind === 'expense' && l.label.startsWith('事件'));
  assert(negEvents.length === 0, '无骰子导致的额外扣款');
}

console.log('\n== CORE-11 T3 退出 ≤ 4500 万 ==');
{
  const g = gotoAge(newGame(), 23);
  g.state.activeProject = {
    tier: snapshot.projects.T3, yearsLeft: 1, capital: 1500000,
  };
  // 19.16：准备度拉满（创作10/沟通10/人脉100 → 准备度 1.6），使 6 点骰收益越过硬顶
  g.state.creation = 10; g.state.comm = 10; g.state.network = 100;
  g.rng.next = () => 0;            // 判定成功
  g.rng.randint = () => 6;         // 6 点
  g.rng.uniform = () => 45000000;  // 区间上限
  setAlloc(g, { learn: 0, job: 0, side: .30, rest: .55, social: .15 });
  const r = g.settle();
  const exit = r.ledger.find(l => l.label.includes('成功退出'));
  assert(exit && exit.value === 45000000, '退出收益硬顶 4500 万',
    exit && String(exit.value));
}

console.log('\n== CORE-12 T1 失败保本：本金返还、压力+10、冷却 2 年 ==');
{
  const g = gotoAge(newGame(), 23);
  g.state.activeProject = { tier: snapshot.projects.T1, yearsLeft: 1, capital: 60000 };
  g.rng.next = () => 0.99;
  g.rng.randint = () => 4;   // 19.17：固定好感骰 4 点（0 压力），隔离 NPC 骰压力
  const pressureBefore = g.state.pressure;
  setAlloc(g, { learn: 0, job: 0, side: .20, rest: .65, social: .15 });
  const r = g.settle();
  assert(r.ledger.some(l => l.label.includes('保本返还') && l.value === 60000),
    '本金 6 万全额返还');
  assert(approx(g.state.pressure, pressureBefore + 10, 0.01), '压力 +10');
  assert(g.state.cooldownUntil === 25, '冷却至 25 岁', String(g.state.cooldownUntil));
}

console.log('\n== CORE-13 社交 5%：沟通 +0.22 ==');
{
  const g = gotoAge(newGame(), 7);
  setAlloc(g, { learn: 0, job: 0, side: 0, rest: .95, social: .05 });
  const before = g.state.comm;
  const r = g.settle();
  assert(r.ok, '分配合法、结算成功');
  assert(approx(g.state.comm - before, 0.22, 0.001), '沟通提升 0.22 级',
    String(g.state.comm - before));
}

console.log('\n== CORE-14 小升初 1 点：不判负、可继续 ==');
{
  const g = gotoAge(newGame(), 11);
  g.rng.randint = () => 1;
  autoAnswer(g);
  setAlloc(g, studentAlloc);
  const r = g.settle();
  assert(r.ok, '11 岁正常结算');
  assert(!g.state.goalsAchieved.has('GOAL-02'), 'GOAL-02 未达成');
  assert(!g.state.finished, '人生继续、不判负');
}

console.log('\n== CORE-15 提前破亿不结束、玩到 60 岁 ==');
{
  const g = gotoAge(newGame(), 30);
  g.state.cash = 100000000;
  assert(!g.state.finished, '30 岁破亿不立即结束');
  while (!g.state.finished) {
    autoAnswer(g);
    setAlloc(g, adultAlloc);
    g.settle();
  }
  assert(g.state.years[g.state.years.length - 1].age === 60, '最终玩到 60 岁');
  assert(g.state.goalsAchieved.has('GOAL-11'), 'GOAL-11 已记录');
}

console.log('\n== CORE-16 结局 target_id 去重 ==');
{
  const g = fullRun(909);
  const ids = Array.from(g.state.codexUnlocked);
  assert(new Set(ids).size === ids.length, '结局/图鉴 ID 无重复');
  assert(ids.filter(x => /^E-ENDING-/.test(x)).length === 1, '仅一个结局 ID');
}

/* ---------- 19.17 新增：NPC 好感独立成长线 / 跨代家族 ---------- */
function chooseOpt(game, eventId, optId) {
  const r = game.chooseOption(eventId, optId);
  if (!r.ok) throw new Error('选项不可选：' + eventId + '/' + optId + ' :: ' + r.reason);
  return r;
}
function retireAt60(game, cash) {
  gotoAge(game, 60);
  if (cash != null) game.state.cash = cash;
  autoAnswer(game);
  setAlloc(game, adultAlloc);
  const r = game.settle();
  if (!r.ok) throw new Error('60 岁结算失败：' + r.reason);
  if (!game.state.finished) throw new Error('60 岁未触发退休');
  return Math.round(game.state.cash - game.state.debt);
}

console.log('\n== CORE-17 跨代：三代上限、新代清空、仅二三代继承传家宝、任一代破亿获资格 ==');
{
  const fam = AgeGridFamily.createFamily(snapshot, { seed: 424242 });
  assert(fam.state.generation === 1 && fam.state.maxGen === 3, '家族从第 1 代开始，上限 3 代');
  const b1 = fam.buffs();
  assert(Object.values(b1).every(v => v === 0), '第一代无传家宝增益', JSON.stringify(b1));
  assert(fam.game.buffs && Object.values(fam.game.buffs).every(v => v === 0), '第一代引擎 buff 为 0');

  // 第一代：3000 万退休 → 达 2000 万门槛但未达 8000 万 → 抽 1 次
  const g1 = fam.game;
  g1.state.npcFavor['NPC-01'] = 66;
  const net1 = retireAt60(g1, 30000000);
  assert(net1 >= 20000000 && net1 < 80000000, '第一代退休净资产落在 [2000 万, 8000 万)', String(net1));
  const rep1 = fam.onGenerationEnd();
  assert(rep1 && !rep1.isLast, '第一代结算后仍有下一代');
  assert(rep1.draws.length === 1, '2000 万档抽 1 件传家宝', JSON.stringify(rep1.draws));
  assert(rep1.draws[0].level === 1, '抽中传家宝初始 1 级');
  assert(!rep1.qualifiedThisGen && !rep1.familyQualified && !rep1.fairQualified, '未破亿：家族榜/公平榜均无资格');
  assert(rep1.newCodex.some(id => /^C-HEIRLOOM-/.test(id)), '首次获得传家宝即解锁图鉴', rep1.newCodex.join(','));

  // 第二代：新局清空个人资源，但继承传家宝 buff
  const g2 = fam.startNextGeneration();
  assert(fam.state.generation === 2, '进入第 2 代');
  const s2 = g2.state;
  assert(s2.cash === 0 && s2.debt === 0 && s2.network === 0 && s2.comm === 1 && s2.creation === 1,
    '新代现金/负债/人脉/技能清空', JSON.stringify({ cash: s2.cash, debt: s2.debt, network: s2.network, comm: s2.comm, creation: s2.creation }));
  assert(s2.npcFavor['NPC-01'] === 10 && s2.npcFavor['NPC-05'] === 0, 'NPC 关系（好感）不继承，回到初始值');
  const b2 = fam.buffs();
  assert(Object.values(b2).some(v => v > 0), '第二代获得传家宝增益', JSON.stringify(b2));
  const dId = rep1.draws[0].id;
  const expectMap = {
    scholar_family: 'initialAcademic', neighbor_network: 'networkRate', business_manual: 'projectSuccessRate',
    pressure_resilience: 'pressureReduction', commercial_insight: 'exitRevenueRate',
  };
  assert(b2[expectMap[dId]] > 0, '第 2 代 buff 命中抽中的传家宝 ' + dId, JSON.stringify(b2));
  if (dId === 'scholar_family') {
    assert(g2.state.academic === 4, '书香门第 1 级：学业起始 +4', String(g2.state.academic));
  }

  // 第二代：1.2 亿退休 → 8000 万档抽 2 次；破亿 → 家族榜资格（公平榜仍看第一代）
  gotoAge(g2, 30);
  g2.state.cash = 120000000;
  assert(!g2.state.finished, '二代提前破亿不结束，仍玩到 60 岁');
  const net2 = retireAt60(g2);
  assert(net2 >= 80000000 && net2 < 200000000, '第二代退休净资产落在 [8000 万, 2 亿)', String(net2));
  const rep2 = fam.onGenerationEnd();
  assert(rep2.qualifiedThisGen && rep2.familyQualified, '任一代破亿 → 获得家族榜资格');
  assert(!rep2.fairQualified, '公平榜只看第一代：第一代未破亿则无资格');
  assert(rep2.draws.length === 2, '8000 万档抽 2 次传家宝', JSON.stringify(rep2.draws));
  assert(rep2.familyTotal === net1 + net2, '家族累计分 = 已退休各代净资产之和');

  // 第三代：0 额外加成，仍玩到 60 岁 → 家族正式结算
  const g3 = fam.startNextGeneration();
  assert(fam.state.generation === 3, '进入第 3 代');
  assert(Object.values(fam.buffs()).some(v => v > 0), '第三代继续继承传家宝');
  const net3 = retireAt60(g3, 20000000);
  const rep3 = fam.onGenerationEnd();
  assert(rep3.isLast && fam.state.phase === 'familyEnded', '第三代退休 → 家族结算完成');
  assert(rep3.familySummary.total === net1 + net2 + net3, '家族总分 = 三代退休净资产总和');
  assert(rep3.familySummary.tier === AgeGridFamily.tierOf(snapshot, net1 + net2 + net3), '按家族总分定段');
  assert(rep1.draws.length === 0 || rep3.draws.length === 0, '第三代退休不再抽传家宝');

  // 公平榜：另一家族第一代破亿 → 获得资格
  const famB = AgeGridFamily.createFamily(snapshot, { seed: 777 });
  retireAt60(famB.game, 105000000);
  const repB = famB.onGenerationEnd();
  assert(repB.fairQualified && repB.familyQualified, '第一代破亿 → 公平榜 + 家族榜资格');
}

console.log('\n== CORE-20 家族结算：六段段位按三代总分定级、家族榜资格独立于段位 ==');
{
  assert(AgeGridFamily.tierOf(snapshot, 49999999) === '青铜·起步', '5000 万以下青铜');
  assert(AgeGridFamily.tierOf(snapshot, 50000000) === '白银·小康', '5000 万起白银');
  assert(AgeGridFamily.tierOf(snapshot, 90000000) === '黄金·兴旺', '9000 万起黄金');
  assert(AgeGridFamily.tierOf(snapshot, 130000000) === '铂金·名门', '1.3 亿起铂金');
  assert(AgeGridFamily.tierOf(snapshot, 180000000) === '钻石·望族', '1.8 亿起钻石');
  assert(AgeGridFamily.tierOf(snapshot, 250000000) === '大师·传奇', '2.5 亿起大师');

  // 40M + 60M + 50M = 150M → 铂金；三代均未破亿 → 无家族榜资格，但仍有段位
  const fam = AgeGridFamily.createFamily(snapshot, { seed: 13579 });
  retireAt60(fam.game, 40000000); fam.onGenerationEnd();
  fam.startNextGeneration();
  retireAt60(fam.game, 60000000); fam.onGenerationEnd();
  fam.startNextGeneration();
  retireAt60(fam.game, 50000000);
  const rep = fam.onGenerationEnd();
  assert(rep.familySummary.total >= 145000000 && rep.familySummary.total < 155000000,
    '三代总分约 1.5 亿', String(rep.familySummary.total));
  assert(rep.familySummary.tier === '铂金·名门', '落在铂金段', rep.familySummary.tier);
  assert(!rep.familyQualified, '未破亿：无家族榜资格（段位与榜单分离）');
  assert(fam.state.archivedFamilies.length === 1, '家族档案写入账号级归档');
}

console.log('\n== CORE-21 新家族：财富/传家宝清空，账号图鉴与结局保留 ==');
{
  const fam = AgeGridFamily.createFamily(snapshot, { seed: 86420 });
  gotoAge(fam.game, 30);
  fam.game.state.npcFavor['NPC-05'] = 75;
  fam.game.state.codexUnlocked.add('C-EVENT-04');
  retireAt60(fam.game, 26000000);
  fam.onGenerationEnd();
  fam.startNextGeneration();
  retireAt60(fam.game, 30000000);
  fam.onGenerationEnd();
  fam.startNextGeneration();
  fam.game.state.codexUnlocked.add('C-EVENT-03');
  retireAt60(fam.game, 28000000);
  const rep = fam.onGenerationEnd();
  assert(rep.isLast, '三代完成');
  const codexBefore = new Set(fam.accountCodexIds());
  assert(codexBefore.has('C-EVENT-04') && codexBefore.has('C-EVENT-03'), '账号图鉴含三代内解锁条目');
  assert(codexBefore.size >= 4, '含结局与传家宝图鉴', Array.from(codexBefore).join(','));
  const nf = fam.startNewFamily();
  assert(fam.state.familyNo === 2 && fam.state.generation === 1, '开启第 2 个家族，回到第一代');
  const lv = fam.state.heirloomLevels;
  assert(Object.values(lv).every(v => v === 0), '新家族传家宝等级清零', JSON.stringify(lv));
  assert(Object.values(fam.buffs()).every(v => v === 0), '新家族第一代无任何传家宝 buff');
  assert(Object.values(nf.buffs).every(v => v === 0), '新家族第一代引擎 buff 为 0');
  assert(nf.state.cash === 0 && nf.state.debt === 0 && nf.state.network === 0 && nf.state.academic === 0,
    '新家族第一代现金/负债/人脉/学业清零');
  assert(nf.state.npcFavor['NPC-05'] === 0 && nf.state.npcFavor['NPC-06'] === 80, '新家族 NPC 好感重置（母亲固定 80）');
  const codexAfter = new Set(fam.accountCodexIds());
  assert(Array.from(codexBefore).every(id => codexAfter.has(id)), '账号图鉴与结局跨家族保留');
  assert(fam.state.familyHistory === undefined && fam.state.history.length === 0, '新家族本家族历史重新累计');
}

console.log('\n== CORE-18 NPC 好感成长：D-SOCIAL 骰、档位被动、6 点跳档、母亲固定 80 ==');
{
  // (a) 成长公式：8 岁 15% 社交，D-SOCIAL 4 点（×1.0），初始好感 10 → +4.65（19.18 NPC_BASE_GAIN=3）
  const g = gotoAge(newGame(), 8);
  g.rng.randint = () => 4;
  g.rng.uniform = () => 1.0;
  setAlloc(g, { learn: .35, job: .15, side: .2, rest: .15, social: .15 });
  autoAnswer(g);
  const r = g.settle();
  const commAfter = 1 + 0.22 * (0.15 / 0.05);                      // 1.66
  const expectGain = 3 * (0.15 / 0.10) * 1.0 * 1.0 * (1 + 0.02 * commAfter);
  assert(approx(g.state.npcFavor['NPC-01'], 10 + expectGain, 0.01),
    '林小满 8 岁好感 10 → ' + (10 + expectGain).toFixed(2), String(g.state.npcFavor['NPC-01']));
  assert(approx(r.year.npcGains['NPC-01'], expectGain, 0.01), '年度记录含 NPC 好感变化');
  assert(g.state.npcFavor['NPC-06'] === 80 && r.year.npcGains['NPC-06'] === undefined,
    '母亲固定 80：不随社交变化');

  // (b) 林小满「朋友档 45」学业互助 +2/年；44 不生效（19.18 校准 60→45）
  const gA = gotoAge(newGame(), 8), gB = gotoAge(newGame(), 8);
  [gA, gB].forEach(x => { x.rng.randint = () => 4; x.rng.uniform = () => 1.0; });
  gA.state.npcFavor['NPC-01'] = 44; gB.state.npcFavor['NPC-01'] = 45;
  [gA, gB].forEach(x => {
    setAlloc(x, { learn: .40, job: .15, side: .2, rest: .25, social: 0 });
    autoAnswer(x); x.settle();
  });
  assert(approx(gB.state.academic - gA.state.academic, 2, 0.001),
    '朋友档起学业互助 +2/年（44 vs 45 差 2）', String(gB.state.academic - gA.state.academic));

  // (c) D-SOCIAL 6 点：已入档后直接进入下一档（25 熟人 → 45 朋友），且每 NPC 只触发一次；未入档不跳档
  const g6 = gotoAge(newGame(), 8);
  g6.rng.randint = () => 6;
  g6.rng.uniform = () => 1.0;
  g6.state.npcFavor['NPC-01'] = 25;
  setAlloc(g6, { learn: 0, job: 0, side: 0, rest: .85, social: .15 });
  autoAnswer(g6);
  const r6 = g6.settle();
  assert(g6.state.npcFavor['NPC-01'] === 45, '6 点直接进入下一档（朋友 45）', String(g6.state.npcFavor['NPC-01']));
  assert(r6.year.npcTierUps.some(x => x.id === 'NPC-01' && x.tier === '朋友'), '记录关系进阶');
  // 未入档（好感 10 < 熟人 20）时 6 点不跳档，走 1.5× 正常增量
  const g0 = gotoAge(newGame(), 8);
  g0.rng.randint = () => 6; g0.rng.uniform = () => 1.0;
  setAlloc(g0, { learn: 0, job: 0, side: 0, rest: .85, social: .15 });
  autoAnswer(g0);
  g0.settle();
  const comm0 = g0.state.comm;
  assert(approx(g0.state.npcFavor['NPC-01'] - 10, 3 * 1.5 * 1.5 * 1.0 * (1 + 0.02 * comm0), 0.01) &&
    g0.state.npcFavor['NPC-01'] < 20,
    '未入档 6 点不跳档（仅 1.5× 增量）', String(g0.state.npcFavor['NPC-01']));
  // 好友感 45 时再次 6 点：不再跳档（每 NPC 仅一次），走 1.5× 普通增长
  gotoAge(g6, 8); g6.state.npcFavor['NPC-01'] = 45;
  setAlloc(g6, { learn: 0, job: 0, side: 0, rest: .85, social: .15 });
  autoAnswer(g6);
  g6.settle();
  const commNow = g6.state.comm;
  assert(approx(g6.state.npcFavor['NPC-01'] - 45, 3 * 1.5 * 1.5 * 1.0 * (1 + 0.02 * commNow), 0.01),
    '第二次 6 点按 1.5× 增长而非跳档', String(g6.state.npcFavor['NPC-01']));

  // (d) 陈老师器重档（60）：高考 D-EXAM 骰点 +1（4→5）
  const gE = gotoAge(newGame(), 17);
  gE.rng.randint = () => 4;
  gE.rng.uniform = () => 1.0;
  gE.state.npcFavor['NPC-02'] = 60;
  autoAnswer(gE);
  setAlloc(gE, { learn: .6, job: 0, side: .15, rest: .1, social: .15 });
  const rE = gE.settle();
  const examRoll = rE.year.rolls.find(x => x.eventId === 'S-EXAM-03');
  assert(examRoll && examRoll.rawPoint === 4 && examRoll.point === 5 && examRoll.bonus === 1,
    '陈老师器重档：高考骰点 4→5', JSON.stringify(examRoll));
  const gE0 = gotoAge(newGame(), 17);
  gE0.rng.randint = () => 4; gE0.rng.uniform = () => 1.0;
  autoAnswer(gE0);
  setAlloc(gE0, { learn: .6, job: 0, side: .15, rest: .1, social: .15 });
  const examRoll0 = gE0.settle().year.rolls.find(x => x.eventId === 'S-EXAM-03');
  assert(examRoll0.point === 4 && examRoll0.bonus === 0, '无陈老师时高考骰点保持 4');

  // (e) 图鉴：陈老师好感达 60 → C-NPC-02 解锁
  assert(gE.state.codexUnlocked.has('C-NPC-02'), '好感达标解锁 C-NPC-02');

  // (f) 母亲高压兜底（19.18）：仅当年初压力 >70 时压力增量 -2/年
  const gh = gotoAge(newGame(), 20), gl = gotoAge(newGame(), 20);
  [gh, gl].forEach(x => { x.rng.randint = () => 4; x.rng.uniform = () => 1.0; });
  gh.state.pressure = 75; gl.state.pressure = 50;
  [gh, gl].forEach(x => {
    setAlloc(x, { learn: 0, job: .5, side: .25, rest: .25, social: 0 });
    autoAnswer(x); x.settle();
  });
  const dHigh = gh.state.pressure - 75, dLow = gl.state.pressure - 50;
  assert(approx(dLow - dHigh, 2, 0.01),
    '母亲高压兜底：年初压力 75 时增量额外 -2（50 时不触发）', dHigh + ' vs ' + dLow);
}

console.log('\n== CORE-19 NPC 主动兑现：好感门槛 + 好感消耗 + 母亲应急周转 ==');
{
  // 老赵：19.18 熟客档门槛 40→70：好感 50 不足 70 → C 选项锁定；80 可选，选中后消耗 20 → 60
  const g = gotoAge(newGame(), 28);
  g.state.npcFavor['NPC-05'] = 50;
  assert(!g.optionAvailability('S-NPC-01', 'C').ok, '老赵好感 50 < 70：主动兑现选项锁定');
  g.state.npcFavor['NPC-05'] = 80;
  assert(g.optionAvailability('S-NPC-01', 'C').ok, '老赵好感 80 ≥ 70：可主动兑现');
  chooseOpt(g, 'S-NPC-01', 'C');
  g.rng.randint = () => 4;          // D-OPP 4 点 ×1.0；D-SOCIAL 不触发（社交 0）
  setAlloc(g, { learn: 0, job: .5, side: .25, rest: .25, social: 0 });
  const r = g.settle();
  assert(g.state.npcFavor['NPC-05'] === 60, '消耗老赵好感 20（80 → 60）', String(g.state.npcFavor['NPC-05']));
  assert(r.year.npcGains['NPC-05'] === -20, '年度记录好感 -20');
  const evt = r.ledger.find(l => l.label.startsWith('事件：'));
  assert(evt && evt.value === 120000, '获得 12 万×D-OPP 引荐机会', evt && String(evt.value));
  assert(r.ledger.some(l => l.label === '好感消耗：客户·老赵 -20'), '账单出现好感消耗条目');

  // 母亲：S-FAM-03 D 向母亲应急周转（+3 万，压力 +2，人情 -1 折算）；固定 80 不变
  const g2 = gotoAge(newGame(), 36);
  assert(g2.optionAvailability('S-FAM-03', 'D').ok, '母亲固定 80：应急周转选项可选');
  chooseOpt(g2, 'S-FAM-03', 'D');
  g2.rng.randint = () => 4;
  setAlloc(g2, { learn: 0, job: .5, side: .25, rest: .25, social: 0 });
  const r2 = g2.settle();
  assert(g2.state.npcFavor['NPC-06'] === 80, '母亲好感保持 80 不降低');
  const evt2 = r2.ledger.find(l => l.label.startsWith('事件：') && l.label.includes('向母亲应急周转'));
  assert(evt2 && evt2.value === 30000, '应急周转到账 3 万', evt2 && String(evt2.value));
}

console.log('\n== CORE-22 收藏点数结算：基础六档 / 外观图鉴 / 重复转化 / 满级溢出 / 资格纪念 / 200 上限 ==');
{
  const C = AgeGridCollection;
  const tierCases = [[40000000, 12, 'SETTLE_1'], [70000000, 18, 'SETTLE_2'], [110000000, 28, 'SETTLE_3'],
    [150000000, 42, 'SETTLE_4'], [200000000, 58, 'SETTLE_5'], [300000000, 80, 'SETTLE_6']];
  let tierOk = true, tierDetail = '';
  tierCases.forEach(([total, pts, tid]) => {
    const a = C.createAccount(snapshot);
    const r = a.settleFamily({ familyNo: 1, total });
    if (!(r.basePoints === pts && r.tierId === tid && r.gained === pts)) {
      tierOk = false; tierDetail += total + '→' + r.basePoints + '/' + r.tierId + '; ';
    }
  });
  assert(tierOk, '结算基础六档 12/18/28/42/58/80', tierDetail);

  // COMMON 纹样（基础 6）：首次进图鉴不发点；第 2/3/4+ 次 6/4/3（HALF_UP）
  const a2 = C.createAccount(snapshot);
  const r1 = a2.settleFamily({ familyNo: 1, total: 40000000, heirloomEverMax: { scholar_family: 1 } });
  assert(r1.newCosmetics.length === 1 && r1.newCosmetics[0].id === 'cos_pattern_scholar_family_l1' && r1.dupPoints === 0,
    '首次获得外观只进图鉴、不发点', JSON.stringify(r1.newCosmetics));
  const r2 = a2.settleFamily({ familyNo: 2, total: 40000000, heirloomEverMax: { scholar_family: 1 } });
  assert(r2.dupPoints === 6 && r2.gained === 12 + 6, '重复第 2 次：COMMON 6 × 1.0 = 6', JSON.stringify(r2.dupDetails));
  const r3 = a2.settleFamily({ familyNo: 3, total: 40000000, heirloomEverMax: { scholar_family: 1 } });
  assert(r3.dupPoints === 4 && r3.gained === 12 + 4, '重复第 3 次：6 × 0.7 = 4.2 → 4（HALF_UP）', String(r3.dupPoints));
  const r4 = a2.settleFamily({ familyNo: 4, total: 40000000, heirloomEverMax: { scholar_family: 1 } });
  assert(r4.dupPoints === 3 && r4.gained === 12 + 3, '重复第 4+ 次：6 × 0.45 = 2.7 → 3（HALF_UP）', String(r4.dupPoints));

  // RARE 徽章（基础 15）与 EPIC 摆件（基础 36）同行验证：2 级 → 纹样+徽章；3 级 → +摆件
  const a3 = C.createAccount(snapshot);
  const s1 = a3.settleFamily({ familyNo: 1, total: 40000000, heirloomEverMax: { scholar_family: 2 } });
  assert(s1.newCosmetics.length === 2 && s1.dupPoints === 0, '2 级授予纹样 + 徽章 2 件外观');
  const s2 = a3.settleFamily({ familyNo: 2, total: 40000000, heirloomEverMax: { scholar_family: 2 } });
  assert(s2.dupPoints === 6 + 15, '第 2 次：COMMON 6 + RARE 15 = 21', String(s2.dupPoints));
  const s3 = a3.settleFamily({ familyNo: 3, total: 40000000, heirloomEverMax: { scholar_family: 2 } });
  assert(s3.dupPoints === 4 + 11, '第 3 次：COMMON 4 + RARE 10.5→11 = 15', String(s3.dupPoints));
  const s4 = a3.settleFamily({ familyNo: 4, total: 40000000, heirloomEverMax: { scholar_family: 2 } });
  assert(s4.dupPoints === 3 + 7, '第 4+ 次：COMMON 3 + RARE 6.75→7 = 10', String(s4.dupPoints));
  const a3b = C.createAccount(snapshot);
  a3b.settleFamily({ familyNo: 1, total: 40000000, heirloomEverMax: { scholar_family: 3 } });
  a3b.settleFamily({ familyNo: 2, total: 40000000, heirloomEverMax: { scholar_family: 3 } });
  const e3 = a3b.settleFamily({ familyNo: 3, total: 40000000, heirloomEverMax: { scholar_family: 3 } });
  assert(e3.dupDetails.find(d => d.rarity === 'EPIC').points === 25, 'EPIC 第 3 次：36 × 0.7 = 25.2 → 25',
    JSON.stringify(e3.dupDetails.find(d => d.rarity === 'EPIC')));

  // 满级溢出：3 级传家宝每件 +18
  const ov = C.createAccount(snapshot).settleFamily({ familyNo: 1, total: 40000000, heirloomEverMax: { scholar_family: 3, business_manual: 2 } });
  assert(ov.overflowCount === 1 && ov.overflowPoints === 18 && ov.gained === 12 + 18,
    '满级溢出：3 级 1 件 × 18 点', JSON.stringify({ c: ov.overflowCount, p: ov.overflowPoints, g: ov.gained }));

  // 资格纪念：FAMILY_RANK 20 / FAIR_RANK 30，每账号每榜仅一次
  const qa = C.createAccount(snapshot);
  const q1 = qa.settleFamily({ familyNo: 1, total: 40000000, familyQualified: true, fairQualified: true });
  assert(q1.qualifyPoints === 50 && q1.gained === 12 + 50, '首次家族榜资格 +20 与公平榜资格 +30', String(q1.qualifyPoints));
  const q2 = qa.settleFamily({ familyNo: 2, total: 40000000, familyQualified: true, fairQualified: true });
  assert(q2.qualifyPoints === 0 && q2.gained === 12, '资格纪念每账号每榜仅发一次', String(q2.qualifyPoints));

  // 单家族上限 200：5 件满级 + 3 亿基础档 + 双资格 → 原始 80 + 90 + 50 = 220 → 实发 200（capped）
  const capA = C.createAccount(snapshot);
  const allMax = { scholar_family: 3, neighbor_network: 3, business_manual: 3, pressure_resilience: 3, commercial_insight: 3 };
  const cr = capA.settleFamily({ familyNo: 1, total: 300000000, heirloomEverMax: allMax, familyQualified: true, fairQualified: true });
  assert(cr.newCosmetics.length === 15, '5 传家宝 × 3 档 = 15 件外观图鉴一次集齐', String(cr.newCosmetics.length));
  assert(cr.basePoints === 80 && cr.overflowCount === 5 && cr.overflowPoints === 90 && cr.qualifyPoints === 50,
    '原始点数 = 基础 80 + 溢出 90 + 纪念 50（无重复转化分）', JSON.stringify({ b: cr.basePoints, o: cr.overflowPoints, q: cr.qualifyPoints }));
  assert(cr.raw === 220 && cr.gained === 200 && cr.capped === true && capA.state.points === 200 && capA.state.totalEarned === 200,
    '单家族上限 200：raw 220 → 实发 200 且标记 capped', JSON.stringify({ raw: cr.raw, gained: cr.gained, capped: cr.capped }));
  const cr2 = capA.settleFamily({ familyNo: 2, total: 300000000, heirloomEverMax: allMax, familyQualified: true, fairQualified: true });
  assert(cr2.dupPoints === 5 * (6 + 15 + 36), '第 2 家族重复转化：5 组(6+15+36)=285', String(cr2.dupPoints));
  assert(cr2.capped === true && cr2.gained === 200 && capA.state.points === 400, '第 2 家族仍触顶 200，余额 400');
}

console.log('\n== CORE-23 收藏商店与配色：解锁条件 / 扣点 / 拒绝非法购买 ==');
{
  const C = AgeGridCollection;
  const a = C.createAccount(snapshot);
  const shop = snapshot.collectionShop;
  const prices = shop.map(s => s.price);
  assert(shop.length === 8 && prices.reduce((x, y) => x + y, 0) === 430 && prices.every((p, i) => i === 0 || p > prices[i - 1]),
    '商店 8 件常驻、价格严格递增、合计 430', prices.join('/'));
  a.settleFamily({ familyNo: 1, total: 70000000 });   // +18 点
  assert(a.state.familiesSettled === 1 && !a.shopUnlocked(), '家族 #1 结算后仍处家族 #1：商店未开放（CP-03）');
  const locked = a.buyShopItem(shop[0].id);
  assert(!locked.ok && /开放/.test(locked.reason), '未开放时购买被拒绝且不扣点', locked.reason);
  assert(a.state.points === 18, '拒绝购买后点数不变', String(a.state.points));
  a.setFamilyNo(2);
  assert(a.shopUnlocked(), '进入家族 #2 后商店开放');
  const poor = a.buyShopItem(shop[0].id);   // 25 点 > 18
  assert(!poor.ok && /不足/.test(poor.reason) && a.state.points === 18, '点数不足（18 < 25）拒绝且不扣点', poor.reason);
  a.settleFamily({ familyNo: 2, total: 300000000 });   // +80 → 98
  const buy = a.buyShopItem(shop[0].id);
  assert(buy.ok && a.state.points === 73 && a.state.shopOwned[shop[0].id] && a.state.shopOwned[shop[0].id].price === 25,
    '购买首件（25 点）：余额 98 → 73 并记入已购', JSON.stringify({ ok: buy.ok, p: a.state.points }));
  assert(a.state.totalSpent === 25 && a.state.ledger[a.state.ledger.length - 1].type === 'SPEND', '扣点记入累计消费与流水');
  const again = a.buyShopItem(shop[0].id);
  assert(!again.ok && /已拥有/.test(again.reason), '重复购买同一展示物被拒绝', again.reason);
  assert(!a.buyShopItem('no_such_item').ok, '不存在的商品被拒绝');
  const col1 = a.buyColor(shop[0].id);
  assert(col1.ok && a.state.points === 53 && a.state.shopColored[shop[0].id], '已购展示物花 20 点解锁第二配色（73 → 53）');
  const col2 = a.buyColor(shop[0].id);
  assert(!col2.ok && /已解锁/.test(col2.reason), '配色每件仅一次，重复被拒绝', col2.reason);
  const col3 = a.buyColor(shop[1].id);
  assert(!col3.ok && /需先拥有/.test(col3.reason), '未拥有的展示物不可配色', col3.reason);
}

console.log('\n== CORE-24 收集榜 A+C：只计首次收藏成就 + 类别完成度加成，点数余额不计分 ==');
{
  const C = AgeGridCollection;
  const a = C.createAccount(snapshot);
  assert(a.score({}).score === 0, '空账号收集榜 0 分');
  a.settleFamily({ familyNo: 1, total: 300000000 });   // +80 点，无外观/无图鉴
  assert(a.state.points === 80 && a.score({}).score === 0, '点数余额/累计获得/流水不计分（80 点仍 0 分）');
  const s1 = a.score({ 'E-ENDING-01': { id: 'E-ENDING-01' } });
  const endCat1 = s1.categories.find(c => c.name === '图鉴·结局');
  assert(endCat1 && endCat1.total === 6 && endCat1.acquired === 1 && endCat1.base === 10 && endCat1.bonusRate === 0 && endCat1.subtotal === 10,
    '图鉴首次 COMMON 10 分（结局 1/6，未达 25% 阶梯无加成）', JSON.stringify(endCat1));

  // 完成度阶梯：50% 享 5% 加成（人物前 3 条按快照稀有度动态计算）
  const npcRows = snapshot.codex.filter(c => c.分类 === '人物').slice(0, 3);
  const npcMap = {}; npcRows.forEach(c => { npcMap[c.target_id] = { id: c.target_id }; });
  const w = snapshot.collectionScore.weights;
  const npcBase = npcRows.reduce((sum, c) => sum + w[c.稀有度], 0);
  const s2 = a.score(npcMap);
  const npcCat = s2.categories.find(c => c.name === '图鉴·人物');
  assert(npcCat.ratio === 0.5 && npcCat.bonusRate === 0.05 && approx(npcCat.bonus, npcBase * 0.05, 0.01) &&
    approx(npcCat.subtotal, npcBase * 1.05, 0.01),
    '类别完成度 50% → 首获分 ×5% 加成', JSON.stringify(npcCat));

  // 100% 完成度：结局 6 条全收集 → 重量 240（10+10+30+30+80+80）×20% = 288
  const endingRows = snapshot.codex.filter(c => c.分类 === '结局');
  const endMap = {}; endingRows.forEach(c => { endMap[c.target_id] = { id: c.target_id }; });
  const endBase = endingRows.reduce((sum, c) => sum + w[c.稀有度], 0);
  const s3 = a.score(endMap);
  const endCat = s3.categories.find(c => c.name === '图鉴·结局');
  assert(endCat.acquired === 6 && endCat.ratio === 1 && endCat.base === endBase && endCat.bonusRate === 0.2 &&
    approx(endCat.subtotal, endBase * 1.2, 0.01),
    '类别完成度 100% → 首获分 ×20% 加成（结局 ' + endBase + ' → ' + endCat.subtotal + '）', JSON.stringify(endCat));

  // 外观首获 / 商店首购计分；重复获得与消费不改变已计成就
  const a2 = C.createAccount(snapshot);
  a2.settleFamily({ familyNo: 1, total: 40000000, heirloomEverMax: { scholar_family: 1 } });   // 12 点 + 1 件 COMMON 外观
  const cos1 = a2.score({}).categories.find(c => c.name === '纯收集品·传家宝外观');
  assert(cos1.total === 15 && cos1.acquired === 1 && cos1.base === 10 && cos1.subtotal === 10, '首次外观 COMMON 10 分（1/15）', JSON.stringify(cos1));
  a2.settleFamily({ familyNo: 2, total: 40000000, heirloomEverMax: { scholar_family: 1 } });   // +12 + 重复 6 = 30 点
  const scRepeat = a2.score({});
  assert(scRepeat.score === 10 && a2.state.points === 30, '重复外观转化得点数 30，但收集榜仍 10 分（不重复计分）');
  a2.setFamilyNo(2);
  const firstShop = snapshot.collectionShop[0];   // 25 点 COMMON
  const b = a2.buyShopItem(firstShop.id);
  assert(b.ok && a2.state.points === 5, '购买后余额 30 → 5（消费不扣收集榜分）');
  const scAfterBuy = a2.score({});
  const shopCat = scAfterBuy.categories.find(c => c.name === '商店展示·首购成就');
  assert(shopCat.total === 8 && shopCat.acquired === 1 && shopCat.base === 10 && shopCat.subtotal === 10,
    '商店首购 COMMON（≤35 点）计 10 分（1/8）', JSON.stringify(shopCat));
  assert(scAfterBuy.score === 20, '收集榜总分 = 外观 10 + 商店首购 10 = 20（与余额 5 点无关）', String(scAfterBuy.score));
  const sumSub = Math.round(scAfterBuy.categories.reduce((s, c) => s + c.subtotal, 0) * 100) / 100;
  assert(scAfterBuy.score === sumSub, '总分等于各类别小计之和', scAfterBuy.score + ' vs ' + sumSub);
  const rar = {};
  a2.shopItems.forEach(it => { rar[it.price] = a2.shopRarity(it); });
  assert(rar[25] === 'COMMON' && rar[35] === 'COMMON' && rar[45] === 'RARE' && rar[65] === 'RARE' && rar[80] === 'EPIC' && rar[95] === 'EPIC',
    '商店稀有度按价格档：≤35 COMMON / ≤65 RARE / >65 EPIC', JSON.stringify(rar));
}

console.log('\n==============================================');
console.log('通过 %d / 失败 %d（共 %d）', pass, fail, pass + fail);
if (fail) { failures.forEach(f => console.log(' - ' + f)); process.exit(1); }
console.log('全部通过 ✓');
