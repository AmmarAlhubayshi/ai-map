// Badge engine, browser edition. Mirrors src/district_agent/badges.py; both are checked
// against data/evaluation/badge_cases_v1.json so the two can never drift apart.
// A badge certifies a measured fact against a published threshold; it is not a score.

export const TIER_ORDER = ["gold", "silver", "bronze", "none", "insufficient_data"];
// Reasons are listed most serious first: a measured failure, then missing data, then partial badges.
const SEVERITY = { none: 0, insufficient_data: 1, bronze: 2, silver: 3, gold: 4 };
const TIER_AR = { gold: "ذهبي", silver: "فضي", bronze: "برونزي" };

function single(def, indicators, standard) {
  const ind = indicators[def.indicator];
  const share = ind?.share_by_radius_m?.[String(def.radius_m)];
  const base = { id: def.id, label: def.label, icon: def.icon, criterion: def.criterion, value: share ?? null, radius_m: def.radius_m };
  if (share === null || share === undefined) {
    return { ...base, tier: "insufficient_data", reason: `${def.label}: لا توجد عينة مقاسة.` };
  }
  const tier = standard.tiers.find((t) => share >= t.min_share);
  if (tier) {
    const better = standard.tiers[standard.tiers.indexOf(tier) - 1];
    return {
      ...base, tier: tier.id,
      reason: better ? `${def.label}: ${share}% من مساحة الحي ضمن ${def.radius_m} م؛ الوسام ${better.label} يتطلب ${better.min_share}%.` : null,
    };
  }
  const bronze = standard.tiers.at(-1);
  if ((ind.mapped_count ?? 0) < standard.min_features_for_negative) {
    return { ...base, tier: "insufficient_data",
      reason: `${def.label}: ${ind.mapped_count ?? 0} معالم فقط مسجلة؛ قلة الرسم لا تثبت غياب الخدمة، فلا يُحكم بالرسوب.` };
  }
  return { ...base, tier: "none",
    reason: `${def.label}: ${share}% فقط من مساحة الحي ضمن ${def.radius_m} م (البرونزي يتطلب ${bronze.min_share}%).` };
}

function byCount(count, gold, silver, bronze) {
  return count >= gold ? "gold" : count >= silver ? "silver" : count >= bronze ? "bronze" : "none";
}

export function computeBadges(indicators, standard) {
  const out = [];
  const byId = {};
  for (const def of standard.badges) {
    let badge;
    if (def.indicator) {
      badge = single(def, indicators, standard);
    } else if (def.composite) {
      const parts = def.composite.map((id) => byId[id]);
      const strong = parts.filter((b) => b.tier === "gold" || b.tier === "silver").length;
      let tier = byCount(strong, 5, 4, 3);
      if (tier === "none" && parts.some((b) => b.tier === "insufficient_data")) tier = "insufficient_data";
      const weak = parts.filter((b) => b.tier !== "gold" && b.tier !== "silver").map((b) => b.label);
      badge = { id: def.id, label: def.label, icon: def.icon, criterion: def.criterion, value: strong, tier,
        reason: weak.length ? `${def.label}: ${strong} من 5 خدمات بمستوى فضي أو أعلى؛ الأضعف: ${weak.join("، ")}.` : null };
    } else {
      const mapped = Object.values(indicators).filter((i) => (i.mapped_count ?? 0) >= standard.min_features_for_negative).length;
      const tier = byCount(mapped, 5, 4, 3);
      badge = { id: def.id, label: def.label, icon: def.icon, criterion: def.criterion, value: mapped, tier,
        reason: mapped < 5 ? `${def.label}: ${mapped} من 5 فئات فيها ${standard.min_features_for_negative} معالم مسجلة على الأقل؛ النتائج الأخرى أقل يقيناً.` : null };
    }
    byId[def.id] = badge;
    out.push(badge);
  }
  return out;
}

export function badgeSummary(badges) {
  const earned = badges.filter((b) => b.tier === "gold" || b.tier === "silver" || b.tier === "bronze");
  const reasons = badges.filter((b) => b.reason)
    .sort((a, b) => SEVERITY[a.tier] - SEVERITY[b.tier])
    .map((b) => b.reason);
  return { earned: earned.length, total: badges.length, gold: badges.filter((b) => b.tier === "gold").length, reasons };
}

export const tierLabel = (tier) => TIER_AR[tier] ?? (tier === "none" ? "لم يتحقق" : "بيانات غير كافية");
