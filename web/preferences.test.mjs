import test from "node:test";
import assert from "node:assert/strict";
import { DEFAULT_PREFERENCES, PREFERENCE_KEY, loadPreferences, savePreferences } from "./preferences.js";

const years = [2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025];
function storage(initial = null) {
  let value = initial;
  return {
    getItem: () => value,
    setItem: (key, next) => { assert.equal(key, PREFERENCE_KEY); value = next; },
    get value() { return value; },
  };
}

test("preferences round-trip only the allowlisted presentation choices", () => {
  const store = storage();
  const preferences = {
    layers: { buildings3d: false, roads: true, labels: false, terrain: true },
    satelliteYear: 2022,
    activeTab: "change",
    visualTheme: "cartoon",
    place: "private place",
    coordinates: [46.7, 24.7],
    search: "private query",
  };
  assert.equal(savePreferences(store, preferences, years), true);
  assert.deepEqual(loadPreferences(store, years), {
    layers: { buildings3d: false, roads: true, labels: false, terrain: true }, satelliteYear: 2022, activeTab: "change", visualTheme: "cartoon",
  });
  assert.equal(store.value.includes("private"), false);
  assert.equal(store.value.includes("46.7"), false);
});

test("corrupt, old, and unsupported values fall back safely", () => {
  assert.deepEqual(loadPreferences(storage("not-json"), years), DEFAULT_PREFERENCES);
  assert.deepEqual(loadPreferences(storage(JSON.stringify({ version: 99, preferences: {} })), years), DEFAULT_PREFERENCES);
  const store = storage();
  savePreferences(store, { layers: { labels: "off" }, satelliteYear: 2040, activeTab: "admin" }, years);
  assert.deepEqual(loadPreferences(store, years), DEFAULT_PREFERENCES);
});

test("blocked browser storage never breaks map use", () => {
  const blocked = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } };
  assert.deepEqual(loadPreferences(blocked, years), DEFAULT_PREFERENCES);
  assert.equal(savePreferences(blocked, DEFAULT_PREFERENCES, years), false);
  assert.equal(savePreferences(null, DEFAULT_PREFERENCES, years), false);
});
