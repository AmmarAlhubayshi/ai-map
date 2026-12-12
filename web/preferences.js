// Persist only low-risk presentation choices. Place names, coordinates, reports,
// search terms, and agent prompts are intentionally outside this schema.
export const PREFERENCE_KEY = "district-intelligence.view-preferences.v1";
export const DEFAULT_PREFERENCES = Object.freeze({
  layers: Object.freeze({ buildings3d: true, roads: true, labels: true, terrain: false }),
  satelliteYear: 2025,
  activeTab: "layers",
  visualTheme: "realistic",
});

const TABS = new Set(["layers", "assess", "badges", "reports", "infra", "change", "agent", "analytics", "settings"]);
const THEMES = new Set(["realistic", "cartoon", "anime"]);

function normalized(value, years) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return DEFAULT_PREFERENCES;
  const layers = value.layers && typeof value.layers === "object" && !Array.isArray(value.layers) ? value.layers : {};
  const fallbackYear = years.includes(DEFAULT_PREFERENCES.satelliteYear)
    ? DEFAULT_PREFERENCES.satelliteYear : (years.at(-1) ?? DEFAULT_PREFERENCES.satelliteYear);
  return {
    layers: {
      buildings3d: typeof layers.buildings3d === "boolean" ? layers.buildings3d : DEFAULT_PREFERENCES.layers.buildings3d,
      roads: typeof layers.roads === "boolean" ? layers.roads : DEFAULT_PREFERENCES.layers.roads,
      labels: typeof layers.labels === "boolean" ? layers.labels : DEFAULT_PREFERENCES.layers.labels,
      terrain: typeof layers.terrain === "boolean" ? layers.terrain : DEFAULT_PREFERENCES.layers.terrain,
    },
    satelliteYear: years.includes(value.satelliteYear) ? value.satelliteYear : fallbackYear,
    activeTab: TABS.has(value.activeTab) ? value.activeTab : DEFAULT_PREFERENCES.activeTab,
    visualTheme: THEMES.has(value.visualTheme) ? value.visualTheme : DEFAULT_PREFERENCES.visualTheme,
  };
}

export function loadPreferences(storage, years) {
  try {
    const raw = storage?.getItem(PREFERENCE_KEY);
    if (!raw) return DEFAULT_PREFERENCES;
    const saved = JSON.parse(raw);
    if (saved.version !== 1) return DEFAULT_PREFERENCES;
    return normalized(saved.preferences, years);
  } catch {
    return DEFAULT_PREFERENCES;
  }
}

export function savePreferences(storage, preferences, years) {
  if (!storage) return false;
  try {
    const safe = normalized(preferences, years);
    storage.setItem(PREFERENCE_KEY, JSON.stringify({ version: 1, preferences: safe }));
    return true;
  } catch {
    // Private browsing and storage quotas must not prevent using the map.
    return false;
  }
}
