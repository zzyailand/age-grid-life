/* 19.19 原型 UI 冒烟测试（Node + 极简 DOM 桩）
 * 校验：加载原型 → 自动演示完整三代 → 家族结算弹窗（含收藏点数结算）→ 收藏馆（三榜/明细/外观/商店）
 * → 开启新家族 → 商店购买/配色 → 再跑完一家族 → 手动重开。
 * 运行：node v3/smoke_ui.js
 */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const htmlPath = path.join(__dirname, '..', 'prototype', 'core-loop-prototype-v3.html');
const html = fs.readFileSync(htmlPath, 'utf-8');
const scripts = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].map(m => m[1]);
if (scripts.length !== 4) throw new Error('期望 4 个内联 script，实际 ' + scripts.length);

let lastCreated = null;
function makeEl(id) {
  return {
    id, innerHTML: '', value: '', textContent: '', dataset: {}, style: {}, className: '',
    onclick: null, onkeydown: null,
    remove() {}, appendChild() {},
  };
}
const els = {};
const appended = [];
const document = {
  getElementById: (id) => els[id] || (els[id] = makeEl(id)),
  querySelectorAll: () => [],
  createElement: () => (lastCreated = makeEl('')),
  body: { appendChild(el) { appended.push(el); } },
};
function lastModalHtml() {
  for (let i = appended.length - 1; i >= 0; i--) {
    if (appended[i].className === 'modal-mask') return appended[i].innerHTML;
  }
  return '';
}
const ctx = {
  document, console, Math, JSON, Object, Array, String, Number, Set, parseInt, parseFloat, isNaN,
  setTimeout: () => {}, clearTimeout: () => {},
};
vm.createContext(ctx);
scripts.forEach((s, i) => vm.runInContext(s, ctx, { filename: 'script' + i }));

function state() {
  return vm.runInContext(
    '({phase: family.state.phase, familyNo: family.state.familyNo, gen: family.state.generation,' +
    ' total: family.state.familyTotal, codex: family.accountCodexIds().length,' +
    ' heirlooms: family.state.heirloomLevels})', ctx);
}

let pass = 0, fail = 0;
function check(cond, name, detail) {
  if (cond) { pass++; console.log('  ✓ ' + name); }
  else { fail++; console.log('  ✗ ' + name + (detail ? ' :: ' + detail : '')); }
}

console.log('\n== 原型 UI 冒烟：家族 #1 自动演示 ==');
check(state().familyNo === 1 && state().gen === 1, '初始进入家族 #1 第 1 代');
const autoBtn = document.getElementById('autoBtn');
if (!autoBtn.onclick) throw new Error('autoBtn 未绑定');
autoBtn.onclick();
let st = state();
check(st.phase === 'familyEnded', '自动演示推进到三代家族结算', JSON.stringify(st));
check(typeof st.total === 'number' && st.total > 0, '家族总分累计为正', String(st.total));
check(st.codex >= 3, '账号图鉴已积累（含结局/传家宝）', String(st.codex));
check(els['familyBar'].innerHTML.includes('三代结算') || els['familyBar'].innerHTML.includes('家族 #1'), '顶栏家族信息已渲染');
check(els['modalNewFamily'] && typeof els['modalNewFamily'].onclick === 'function', '家族结算弹窗出现「开启全新家族」');
const coll1 = vm.runInContext('({points: family.collection.state.points, settled: family.collection.state.familiesSettled, unlocked: family.collection.shopUnlocked(), score: family.collectionScore().score, cosmetics: Object.keys(family.collection.state.accountCosmetics).length})', ctx);
check(coll1.settled === 1 && coll1.points > 0 && !coll1.unlocked, '家族 #1 结算后发放收藏点数且商店仍锁定（CP-03）', JSON.stringify(coll1));
check(els['familyBar'].innerHTML.includes('收藏点') && els['familyBar'].innerHTML.includes('收集分'), '家族栏显示收藏点数与收集榜分数');
const famEndHtml = lastCreated ? lastCreated.innerHTML : '';
check(famEndHtml.includes('收藏点数结算') && famEndHtml.includes('实发收藏点数') && famEndHtml.includes('打开收藏馆'), '家族结算弹窗展示收藏点数结算明细与收藏馆入口');

console.log('\n== 原型 UI 冒烟：收藏馆（三榜 / 明细 / 外观图鉴 / 商店） ==');
check(typeof els['modalCollectBtn'].onclick === 'function', '结算弹窗「打开收藏馆」按钮已绑定');
els['modalCollectBtn'].onclick();
const collHtml = lastCreated ? lastCreated.innerHTML : '';
check(collHtml.includes('收藏馆') && collHtml.includes('三榜速览') && collHtml.includes('收集榜明细') && collHtml.includes('外观图鉴') && collHtml.includes('收藏商店'),
  '收藏馆弹窗渲染三榜、收集榜明细、外观图鉴与商店');
check(collHtml.includes('公平轮回榜') && collHtml.includes('家族传承榜') && collHtml.includes('收集榜'), '三榜速览均出现');
check(collHtml.includes('商店尚未开放'), '家族 #1 结算后仍在家族 #1：商店显示未开放提示');
check(collHtml.includes('书香门第传家纹样') || collHtml.includes('传家纹样'), '外观图鉴列出 15 件传家宝外观');
check(typeof els['collectClose'].onclick === 'function', '收藏馆关闭按钮已绑定');

console.log('\n== 原型 UI 冒烟：开启新家族并再跑一家族 ==');
els['modalNewFamily'].onclick();
st = state();
check(st.familyNo === 2 && st.gen === 1 && st.phase === 'playing', '进入家族 #2 第 1 代', JSON.stringify(st));
check(Object.values(st.heirlooms).every(v => v === 0), '新家族传家宝等级清零', JSON.stringify(st.heirlooms));
const beforeCodex = st.codex;
autoBtn.onclick();
st = state();
check(st.phase === 'familyEnded' && st.familyNo === 2, '家族 #2 自动演示完成');
check(st.codex >= beforeCodex, '账号图鉴跨家族保留（只增不减）', beforeCodex + ' → ' + st.codex);
const coll2 = vm.runInContext('({points: family.collection.state.points, settled: family.collection.state.familiesSettled, unlocked: family.collection.shopUnlocked(), score: family.collectionScore().score})', ctx);
check(coll2.settled === 2 && coll2.unlocked, '家族 #2 结算后可进入商店（已结算 2 家族、处于家族 2）', JSON.stringify(coll2));

console.log('\n== 原型 UI 冒烟：收藏商店购买 / 配色闭环 ==');
vm.runInContext('family.collection.state.points = 200;', ctx);
const buyRes = vm.runInContext('collectBuy(SNAPSHOT.collectionShop[0].id)', ctx);
check(buyRes && buyRes.ok === true, '点击兑换首个展示物成功', JSON.stringify(buyRes));
const colRes = vm.runInContext('collectColor(SNAPSHOT.collectionShop[0].id)', ctx);
check(colRes && colRes.ok === true, '已购展示物解锁第二配色成功', JSON.stringify(colRes));
const colAgain = vm.runInContext('collectColor(SNAPSHOT.collectionShop[0].id)', ctx);
check(colAgain && colAgain.ok === false, '重复配色被拒绝');
const shopHtml = lastModalHtml();
check(shopHtml.includes('已拥有') && shopHtml.includes('已解锁配色'), '收藏馆重渲染反映已购与已配色状态',
  'len=' + shopHtml.length);
const buyState = vm.runInContext('({points: family.collection.state.points, spent: family.collection.state.totalSpent, owned: Object.keys(family.collection.state.shopOwned).length, colored: Object.keys(family.collection.state.shopColored).length, score: family.collectionScore().score})', ctx);
check(buyState.owned === 1 && buyState.colored === 1 && buyState.spent === 45 && buyState.points === 155,
  '购买 25 点 + 配色 20 点：累计消费 45、余额 155、已购 1 件已配色 1 件', JSON.stringify(buyState));

console.log('\n== 原型 UI 冒烟：手动重开 + 首年渲染 ==');
document.getElementById('restartBtn').onclick();
st = state();
check(st.familyNo === 1 && st.gen === 1 && st.phase === 'playing', '重开回到家族 #1 第 1 代');
const content = els['content'].innerHTML;
check(content.includes('NPC 好感') && content.includes('林小满') && content.includes('母亲'), '主界面包含 NPC 好感面板');
check(els['familyBar'].innerHTML.includes('本代无传家宝'), '第一代家族栏标注无传家宝');
check(els['bottombar'].innerHTML.includes('净资产'), '底部状态栏正常渲染');
const collReset = vm.runInContext('({points: family.collection.state.points, settled: family.collection.state.familiesSettled, owned: Object.keys(family.collection.state.shopOwned).length, score: family.collectionScore().score})', ctx);
check(collReset.points === 0 && collReset.settled === 0 && collReset.owned === 0 && collReset.score === 0, '重开后账号级收藏进度重置为初始态', JSON.stringify(collReset));

console.log('\n==============================================');
console.log('通过 %d / 失败 %d（共 %d）', pass, fail, pass + fail);
if (fail) process.exit(1);
console.log('全部通过 ✓');