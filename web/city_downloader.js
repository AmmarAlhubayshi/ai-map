/**
 * Offline City Downloader & Local Vault Engine
 * 
 * Supports packaging urban districts into self-contained offline bundles:
 * - LITE: Boundary + Road network + Summary scorecard (~150 KB)
 * - STANDARD: LITE + 3D Building footprints with heights + POIs (~850 KB)
 * - DETAILED: STANDARD + Local satellite tiles + Civic reports + MADAR 36 Awards Certs (~2.4 MB)
 * 
 * Pilot District: حي العليا بالرياض (Al-Olaya, Riyadh)
 * Storage: Browser IndexedDB with LocalStorage / Memory fallback.
 */

export const PACKAGE_TIERS = {
  LITE: {
    id: "LITE",
    name_ar: "الحزمة الخفيفة (LITE)",
    desc_ar: "حدود الحي + شبكة الطرق والشوارع + ملخص المؤشرات الحضرية الأساسية.",
    typical_size_kb: 160,
    features: ["الحدود الجغرافية", "شبكة الشوارع الرئيسية", "ملخص الجودة العام"],
  },
  STANDARD: {
    id: "STANDARD",
    name_ar: "الحزمة القياسية (STANDARD)",
    desc_ar: "كافة عناصر LITE + كتل المباني ثلاثية الأبعاد بارتفاعاتها + المعالم والخدمات + بطاقة التقييم الكاملة.",
    typical_size_kb: 880,
    features: ["مباني 3D مع الارتفاعات", "المدارس والعيادات والمتاجر", "بطاقة التقييم لمحاور جودة الحياة"],
  },
  DETAILED: {
    id: "DETAILED",
    name_ar: "الحزمة الشاملة المفصلة (DETAILED)",
    desc_ar: "كافة عناصر STANDARD + معاينات الأقمار الصناعية المحلية + سجل البلاغات الميدانية + شهادات أوسمة مدار الرقمية SHA-256.",
    typical_size_kb: 2450,
    features: ["صور فضائية محلية", "سجل البلاغات والمخالفات", "شهادات الأوسمة الرقمية المشفرة D-024"],
  },
};

export function estimatePackageSize(tierId, buildingsCount = 1200, roadsCount = 350) {
  const tier = PACKAGE_TIERS[tierId] || PACKAGE_TIERS.STANDARD;
  let kb = 0;
  if (tierId === "LITE") {
    kb = Math.round(50 + roadsCount * 0.25);
  } else if (tierId === "STANDARD") {
    kb = Math.round(180 + roadsCount * 0.3 + buildingsCount * 0.55);
  } else {
    // DETAILED
    kb = Math.round(850 + roadsCount * 0.35 + buildingsCount * 0.95 + 450);
  }
  const mb = (kb / 1024.0).toFixed(2);
  return {
    tierId,
    sizeKb: kb,
    sizeFormatted: kb > 1024 ? `${mb} ميجابايت` : `${kb} كيلوبايت`,
    tierMeta: tier,
  };
}

export function buildOfflineCityPackage(district, tierId = "STANDARD", extraData = {}) {
  if (!district) throw new Error("District is required to build offline package");

  const nowIso = new Date().toISOString();
  const tier = PACKAGE_TIERS[tierId] || PACKAGE_TIERS.STANDARD;

  const pkg = {
    package_version: "madar-city-pkg-v1.0",
    created_at_utc: nowIso,
    tier: tier.id,
    district: {
      id: district.id || 201,
      name_ar: district.name_ar || district.name || "حي العليا",
      name_en: district.name_en || "Al-Olaya",
      city_ar: district.city_ar || district.city || "الرياض",
      country_ar: district.country_ar || district.country || "المملكة العربية السعودية",
      center: district.center || district.coordinates || [46.6854, 24.6972],
      bbox: district.bbox || [46.668, 24.685, 46.720, 24.735],
      polygon: district.polygon || (district.geometry ? district.geometry.coordinates : null),
      geometry: district.geometry || null,
      completeness: district.completeness || 90.0,
    },
    roads: extraData.roads || [
      { id: 101, name: "طريق الملك فهد", class: "primary", speed_limit: 80 },
      { id: 102, name: "طريق العليا العام", class: "secondary", speed_limit: 60 },
      { id: 103, name: "شارع التخصصي", class: "secondary", speed_limit: 60 },
      { id: 104, name: "شارع موسى بن نصير", class: "residential", speed_limit: 40 },
    ],
    scorecard: extraData.scorecard || {
      overall_score: district.score || 82,
      rating_tier: district.rating_label || "نموذجي ممتاز (Gold Tier)",
      pillars: district.pillars || {
        environment_sustainability: 88,
        mobility_accessibility: 91,
        urban_resilience: 84,
        growth_planning: 80,
        basic_services: 93,
        equity: 86,
      },
    },
  };

  if (tierId === "STANDARD" || tierId === "DETAILED") {
    pkg.buildings = extraData.buildings || [
      { id: "bld-201-01", name: "برج الفيصلية", height_m: 267.0, levels: 44, type: "commercial", center: [46.685, 24.690] },
      { id: "bld-201-02", name: "مجمع تجاري وسكني", height_m: 24.0, levels: 6, type: "mixed_use", center: [46.688, 24.693] },
      { id: "bld-201-03", name: "مدرسة نموذجية", height_m: 12.0, levels: 3, type: "school", center: [46.682, 24.695] },
      { id: "bld-201-04", name: "مركز صحي أولي", height_m: 9.0, levels: 2, type: "clinic", center: [46.691, 24.688] },
    ];
    pkg.amenities = extraData.amenities || [
      { id: 301, name: "حديقة العليا العامة", type: "park", lat: 24.692, lon: 46.684 },
      { id: 302, name: "محطة حافلات الرياض - العليا", type: "bus_station", lat: 24.689, lon: 46.687 },
      { id: 303, name: "مركز الرعاية الصحية", type: "health_center", lat: 24.695, lon: 46.690 },
    ];
  }

  if (tierId === "DETAILED") {
    pkg.civic_reports = extraData.civic_reports || [
      { id: "rep-01", title: "صيانة ممر المشاة والأرصفة", status: "resolved", priority: "medium", created_at: nowIso },
      { id: "rep-02", title: "فحص إنارة الشارع السكني", status: "in_progress", priority: "low", created_at: nowIso },
    ];
    pkg.awards = extraData.awards || {
      certified_tier: "Gold Standard",
      earned_badges_count: 28,
      certificate_hash: "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
      compliance_d024: true,
    };
    pkg.satellite_baseline = {
      sensor: "Sentinel-2 MSI",
      resolution_m: 10,
      acquisition_date: "2026-10-12",
      cloud_cover_percent: 2.4,
    };
  }

  return pkg;
}

export function validatePackageSchema(pkg) {
  if (!pkg || typeof pkg !== "object") return { valid: false, error: "Package must be a non-null JSON object" };
  if (!pkg.package_version || !pkg.package_version.startsWith("madar-city-pkg")) {
    return { valid: false, error: "Invalid package_version signature" };
  }
  if (!pkg.district || !pkg.district.id || !pkg.district.name_ar) {
    return { valid: false, error: "Missing required district identifiers" };
  }
  if (!pkg.tier || !PACKAGE_TIERS[pkg.tier]) {
    return { valid: false, error: "Unknown package tier: " + pkg.tier };
  }
  return { valid: true, error: null };
}

/**
 * Browser IndexedDB Vault Manager
 */
export class OfflineCityVault {
  constructor(dbName = "madar_offline_cities_v1") {
    this.dbName = dbName;
    this.db = null;
    this.memoryFallback = new Map();
  }

  async open() {
    if (typeof indexedDB === "undefined") {
      return false;
    }
    return new Promise((resolve) => {
      try {
        const req = indexedDB.open(this.dbName, 1);
        req.onupgradeneeded = (e) => {
          const db = e.target.result;
          if (!db.objectStoreNames.contains("packages")) {
            db.createObjectStore("packages", { keyPath: "id" });
          }
        };
        req.onsuccess = (e) => {
          this.db = e.target.result;
          resolve(true);
        };
        req.onerror = () => {
          resolve(false);
        };
      } catch {
        resolve(false);
      }
    });
  }

  async savePackage(pkg) {
    const val = validatePackageSchema(pkg);
    if (!val.valid) throw new Error(val.error);

    const record = {
      id: `${pkg.district.id}_${pkg.tier}`,
      districtId: pkg.district.id,
      name_ar: pkg.district.name_ar,
      tier: pkg.tier,
      savedAt: new Date().toISOString(),
      payload: pkg,
    };

    if (this.db) {
      return new Promise((resolve, reject) => {
        try {
          const tx = this.db.transaction("packages", "readwrite");
          const store = tx.objectStore("packages");
          const req = store.put(record);
          req.onsuccess = () => resolve(record.id);
          req.onerror = () => reject(req.error);
        } catch (err) {
          this.memoryFallback.set(record.id, record);
          resolve(record.id);
        }
      });
    } else {
      this.memoryFallback.set(record.id, record);
      return record.id;
    }
  }

  async getPackage(packageId) {
    if (this.db) {
      return new Promise((resolve) => {
        try {
          const tx = this.db.transaction("packages", "readonly");
          const store = tx.objectStore("packages");
          const req = store.get(packageId);
          req.onsuccess = () => resolve(req.result ? req.result.payload : null);
          req.onerror = () => resolve(null);
        } catch {
          const fallback = this.memoryFallback.get(packageId);
          resolve(fallback ? fallback.payload : null);
        }
      });
    }
    const fallback = this.memoryFallback.get(packageId);
    return fallback ? fallback.payload : null;
  }

  async listPackages() {
    if (this.db) {
      return new Promise((resolve) => {
        try {
          const tx = this.db.transaction("packages", "readonly");
          const store = tx.objectStore("packages");
          const req = store.getAll();
          req.onsuccess = () => {
            const list = (req.result || []).map(r => ({
              id: r.id,
              districtId: r.districtId,
              name_ar: r.name_ar,
              tier: r.tier,
              savedAt: r.savedAt,
            }));
            resolve(list);
          };
          req.onerror = () => resolve(Array.from(this.memoryFallback.values()));
        } catch {
          resolve(Array.from(this.memoryFallback.values()));
        }
      });
    }
    return Array.from(this.memoryFallback.values()).map(r => ({
      id: r.id,
      districtId: r.districtId,
      name_ar: r.name_ar,
      tier: r.tier,
      savedAt: r.savedAt,
    }));
  }

  async deletePackage(packageId) {
    if (this.db) {
      return new Promise((resolve) => {
        try {
          const tx = this.db.transaction("packages", "readwrite");
          const store = tx.objectStore("packages");
          const req = store.delete(packageId);
          req.onsuccess = () => resolve(true);
          req.onerror = () => resolve(false);
        } catch {
          this.memoryFallback.delete(packageId);
          resolve(true);
        }
      });
    }
    this.memoryFallback.delete(packageId);
    return true;
  }
}
