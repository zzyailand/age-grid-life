/* ============================================================
 * 年龄走格人生模拟 · 收藏闭环 V3（19.19 CORE-22/23/24）
 * 纯逻辑模块（无 DOM 依赖），浏览器与 Node 均可运行。
 *
 * 口径（对齐 V0.7.1 收藏点数 / V0.7.2 收集榜 A+C / V0.6 评分）：
 *   - 账号级永久保留：收藏点数、外观图鉴、商店已购、配色、收集榜、资格纪念；
 *   - 每家族三代退休结算时发点：基础档（六档）+ 重复外观转化（递减）+
 *     满级溢出（3 级传家宝 18/件）+ 榜单资格纪念（每账号每榜一次）；
 *     单家族总产出硬上限 FAMILY_POINT_CAP(200)；
 *   - 外观图鉴：本次家族历代最高等级达到 1/2/3 级 → 授予纹样/徽章/典藏摆件；
 *     首次只进图鉴不发点；第 2 次起按稀有度单价 × 系数（1.0/0.7/0.45）转点数；
 *   - 商店：完成第 1 个家族结算后、进入第 2 个家族起开放；8 件合计 430 点；
 *     已购展示物可花 20 点解锁一次第二配色/镀金；
 *   - 收集榜 A+C：只计首次图鉴/外观/商店首购成就分 + 类别完成度阶梯加成；
 *     点数余额、累计获得、重复转化与消费流水不计分（CB-02/03/05）。
 * ============================================================ */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory(root, true);
  else root.AgeGridCollection = factory(root, false);
})(typeof self !== 'undefined' ? self : this, function (root, isNode) {
  'use strict';

  function roundHalfUp(v) { return Math.floor(v + 0.5); }
  function round2(v) { return Math.round(v * 100) / 100; }

  function createAccount(snapshot) {
    const params = snapshot.collectionParams || {};
    const tiers = snapshot.collectionTiers || [];
    const dupRules = snapshot.collectionDuplicate || {};
    const cosmetics = snapshot.collectionCosmetics || [];
    const shopItems = snapshot.collectionShop || [];
    const overflowCfg = snapshot.collectionOverflow || { level: 3, pointPerItem: 18 };
    const qualifyCfg = snapshot.collectionQualifyBonus || { FAMILY_RANK: 20, FAIR_RANK: 30 };
    const colorCfg = snapshot.collectionColor || { price: 20 };
    const scoreCfg = snapshot.collectionScore || {
      weights: { COMMON: 10, RARE: 30, EPIC: 80, LEGENDARY: 200 },
      bonusLadder: [[0, 0], [0.25, 0.02], [0.5, 0.05], [0.75, 0.10], [1.0, 0.20]],
      shopCommonMaxPrice: 35, shopRareMaxPrice: 65,
    };

    const state = {
      points: 0,
      totalEarned: 0,
      totalSpent: 0,
      familiesSettled: 0,
      cosmeticOwned: {},     // cosmetic_id -> 累计获得次数（账号级）
      accountCosmetics: {},  // cosmetic_id -> 首次获得记录（外观图鉴）
      shopOwned: {},         // shop_item_id -> 购买记录
      shopColored: {},       // shop_item_id -> true（已解锁第二配色）
      qualifyClaimed: {},    // FAMILY_RANK / FAIR_RANK -> 首次达成家族序号
      settlements: [],       // 各家族收藏点数结算记录
      ledger: [],            // 点数流水（只追加）
    };
    let currentFamilyNo = 1;

    function setFamilyNo(no) { currentFamilyNo = no; }

    function shopUnlocked() {
      const need = params.SHOP_OPEN_AFTER_FAMILY_INDEX != null ? params.SHOP_OPEN_AFTER_FAMILY_INDEX : 2;
      return state.familiesSettled >= 1 && currentFamilyNo >= need;
    }

    function tierFor(total) {
      for (const t of tiers) {
        if (total >= t.min && (t.max == null || total < t.max)) return t;
      }
      return tiers.length ? tiers[tiers.length - 1] : { tierId: null, basePoints: 0 };
    }

    /** 家族三代退休正式结算：计算并发放收藏点数 */
    function settleFamily(info) {
      info = info || {};
      const familyNo = info.familyNo != null ? info.familyNo : (state.familiesSettled + 1);
      const total = info.total || 0;
      const tier = tierFor(total);
      const basePoints = tier.basePoints || 0;

      const newCosmetics = [];
      const dupDetails = [];
      let dupPoints = 0;
      const everMax = info.heirloomEverMax || {};
      cosmetics.forEach(c => {
        const lv = everMax[c.heirloomId] || 0;
        if (lv < c.requiredLevel) return;
        const occ = (state.cosmeticOwned[c.id] || 0) + 1;
        state.cosmeticOwned[c.id] = occ;
        if (occ === 1) {
          state.accountCosmetics[c.id] = {
            id: c.id, name: c.name, type: c.type, rarity: c.rarity,
            heirloomId: c.heirloomId, requiredLevel: c.requiredLevel,
            firstFamily: familyNo, occurrence: 1,
          };
          newCosmetics.push({ id: c.id, name: c.name, rarity: c.rarity });
        } else {
          const rule = dupRules[c.rarity] || {
            basePoint: c.duplicateBasePoint || 0, factor2: 1, factor3: 0.7, factor4: 0.45,
          };
          const factor = occ === 2 ? rule.factor2 : (occ === 3 ? rule.factor3 : rule.factor4);
          const pts = roundHalfUp(rule.basePoint * factor);
          dupPoints += pts;
          dupDetails.push({
            id: c.id, name: c.name, rarity: c.rarity,
            occurrence: occ, factor: factor, points: pts,
          });
        }
      });

      let overflowCount = 0;
      Object.keys(everMax).forEach(hid => {
        if ((everMax[hid] || 0) >= overflowCfg.level) overflowCount += 1;
      });
      const overflowPoints = overflowCount * overflowCfg.pointPerItem;

      const qualifyDetails = [];
      let qualifyPoints = 0;
      if (info.familyQualified && !state.qualifyClaimed.FAMILY_RANK) {
        state.qualifyClaimed.FAMILY_RANK = familyNo;
        qualifyPoints += qualifyCfg.FAMILY_RANK;
        qualifyDetails.push({ rank: 'FAMILY_RANK', points: qualifyCfg.FAMILY_RANK });
      }
      if (info.fairQualified && !state.qualifyClaimed.FAIR_RANK) {
        state.qualifyClaimed.FAIR_RANK = familyNo;
        qualifyPoints += qualifyCfg.FAIR_RANK;
        qualifyDetails.push({ rank: 'FAIR_RANK', points: qualifyCfg.FAIR_RANK });
      }

      const raw = basePoints + dupPoints + overflowPoints + qualifyPoints;
      const cap = params.FAMILY_POINT_CAP != null ? params.FAMILY_POINT_CAP : 200;
      const gained = Math.min(raw, cap);
      const capped = raw > cap;

      state.points += gained;
      state.totalEarned += gained;
      state.familiesSettled = Math.max(state.familiesSettled, familyNo);

      const record = {
        familyNo, total, tierId: tier.tierId,
        basePoints, dupPoints, dupDetails, newCosmetics,
        overflowCount, overflowPoints,
        qualifyPoints, qualifyDetails,
        raw, gained, capped,
        balanceAfter: state.points,
        familiesSettled: state.familiesSettled,
        shopUnlocked: shopUnlocked(),
      };
      state.settlements.push(record);
      state.ledger.push({
        familyNo, type: 'EARN', label: '家族 #' + familyNo + ' 三代结算', points: gained,
      });
      return record;
    }

    function findShopItem(id) { return shopItems.find(x => x.id === id) || null; }

    function shopRarity(item) {
      if (item.price <= scoreCfg.shopCommonMaxPrice) return 'COMMON';
      if (item.price <= scoreCfg.shopRareMaxPrice) return 'RARE';
      return 'EPIC';
    }

    /** 兑换商店展示物（需完成第 1 个家族结算并进入第 2 个家族） */
    function buyShopItem(id) {
      const item = findShopItem(id);
      if (!item) return { ok: false, reason: '商品不存在' };
      if (!shopUnlocked()) {
        const need = params.SHOP_OPEN_AFTER_FAMILY_INDEX != null ? params.SHOP_OPEN_AFTER_FAMILY_INDEX : 2;
        return { ok: false, reason: '完成第 1 个家族三代结算并进入第 ' + need + ' 个家族后开放收藏商店' };
      }
      if (state.shopOwned[id]) return { ok: false, reason: '已拥有该展示物' };
      if (state.points < item.price) {
        return { ok: false, reason: '收藏点数不足（需要 ' + item.price + '，当前 ' + state.points + '）' };
      }
      state.points -= item.price;
      state.totalSpent += item.price;
      state.shopOwned[id] = {
        id: item.id, name: item.name, itemType: item.itemType, price: item.price,
        familyNo: currentFamilyNo, order: Object.keys(state.shopOwned).length + 1,
      };
      state.ledger.push({ type: 'SPEND', label: '兑换 ' + item.name, points: -item.price });
      return { ok: true, item, balance: state.points };
    }

    /** 已购展示物解锁第二配色/镀金（每件一次，20 点） */
    function buyColor(id) {
      if (!state.shopOwned[id]) return { ok: false, reason: '需先拥有该展示物' };
      if (state.shopColored[id]) return { ok: false, reason: '该展示物已解锁第二配色' };
      const price = colorCfg.price;
      if (state.points < price) {
        return { ok: false, reason: '收藏点数不足（需要 ' + price + '）' };
      }
      state.points -= price;
      state.totalSpent += price;
      state.shopColored[id] = true;
      state.ledger.push({ type: 'SPEND', label: '配色解锁 ' + state.shopOwned[id].name, points: -price });
      return { ok: true, price, balance: state.points };
    }

    function bonusRateOf(ratio) {
      let rate = 0;
      (scoreCfg.bonusLadder || []).forEach(step => {
        if (ratio + 1e-9 >= step[0]) rate = step[1];
      });
      return rate;
    }

    /** 收集榜 A+C 计分：首次图鉴 + 首次外观 + 商店首购成就 + 类别完成度阶梯加成 */
    function score(accountCodex) {
      const codexMap = accountCodex || {};
      const weights = scoreCfg.weights || {};
      const categories = [];

      function addCategory(name, items) {
        let acquired = 0, base = 0;
        items.forEach(it => {
          if (!it.owned) return;
          acquired += 1;
          base += weights[it.rarity] || 0;
        });
        const ratio = items.length ? acquired / items.length : 0;
        const rate = bonusRateOf(ratio);
        const bonus = base * rate;
        categories.push({
          name, total: items.length, acquired,
          ratio: Math.round(ratio * 1000) / 1000,
          base: round2(base), bonusRate: rate, bonus: round2(bonus),
          subtotal: round2(base + bonus),
        });
      }

      // 图鉴分类（顺序与 codex 一致：结局 / 人物 / 事件 / 传家宝）
      const codexByCat = {};
      const codexOrder = [];
      (snapshot.codex || []).forEach(c => {
        if (!codexByCat[c.分类]) { codexByCat[c.分类] = []; codexOrder.push(c.分类); }
        codexByCat[c.分类].push({
          id: c.target_id, rarity: c.稀有度, owned: !!codexMap[c.target_id],
        });
      });
      codexOrder.forEach(cat => addCategory('图鉴·' + cat, codexByCat[cat]));

      addCategory('纯收集品·传家宝外观', cosmetics.map(c => ({
        id: c.id, rarity: c.rarity, owned: !!state.accountCosmetics[c.id],
      })));
      addCategory('商店展示·首购成就', shopItems.map(s => ({
        id: s.id, rarity: shopRarity(s), owned: !!state.shopOwned[s.id],
      })));

      const totalScore = round2(categories.reduce((acc, c) => acc + c.subtotal, 0));
      return {
        score: totalScore,
        categories,
        codexCount: Object.keys(codexMap).length,
        cosmeticCount: Object.keys(state.accountCosmetics).length,
        shopCount: Object.keys(state.shopOwned).length,
      };
    }

    return {
      state,
      params,
      setFamilyNo,
      getFamilyNo: () => currentFamilyNo,
      shopUnlocked,
      settleFamily,
      findShopItem,
      shopRarity,
      buyShopItem,
      buyColor,
      score,
      shopItems,
      cosmetics,
    };
  }

  return { createAccount, roundHalfUp };
});