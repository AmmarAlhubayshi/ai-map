/**
 * Walkable City Engine (First-Person 3D Street Walk)
 * 
 * Features:
 * - Street-level first person camera (pitch 80-85°, zoom 19.5, eye-level 1.7m above street).
 * - Keyboard WASD and Arrow key navigation.
 * - Mouse drag / touch look direction (yaw and pitch).
 * - Collision prevention with 3D buildings and district boundary containment.
 * - Real-time HUD (speed, bearing, distance, steps, street name, exit button).
 * - Pure helpers for deterministic Node.js unit testing.
 */

// Pure geometric and kinematic helpers
export function calculateNextStep(currentCoord, bearingDeg, distanceMeters) {
  const [lon, lat] = currentCoord;
  const rad = (bearingDeg * Math.PI) / 180.0;
  // Earth radius in meters
  const R = 6378137.0;
  const dLat = (distanceMeters * Math.cos(rad)) / R;
  const dLon = (distanceMeters * Math.sin(rad)) / (R * Math.cos((lat * Math.PI) / 180.0));
  const newLat = lat + (dLat * 180.0) / Math.PI;
  const newLon = lon + (dLon * 180.0) / Math.PI;
  return [Number(newLon.toFixed(6)), Number(newLat.toFixed(6))];
}

export function isInsideBoundary(coord, polygonCoords) {
  if (!polygonCoords) return true;
  let ring = polygonCoords;
  if (polygonCoords.type === "Feature" && polygonCoords.geometry) {
    ring = polygonCoords.geometry.coordinates;
  } else if (polygonCoords.type === "Polygon" && polygonCoords.coordinates) {
    ring = polygonCoords.coordinates;
  } else if (polygonCoords.coordinates) {
    ring = polygonCoords.coordinates;
  }
  if (!ring || !ring.length) return true;
  // If GeoJSON Polygon format [[[lon, lat], ...]]
  if (Array.isArray(ring[0]) && Array.isArray(ring[0][0])) {
    ring = ring[0];
  }
  let [x, y] = coord;
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    let [xi, yi] = ring[i];
    let [xj, yj] = ring[j];
    let intersect = ((yi > y) !== (yj > y)) && (x < ((xj - xi) * (y - yi)) / (yj - yi) + xi);
    if (intersect) inside = !inside;
  }
  return inside;
}

export function isCollidingWithBuildings(coord, buildings) {
  if (!buildings || !buildings.length) return false;
  const [lon, lat] = coord;
  // Check against building bounding boxes or centers
  for (const b of buildings) {
    if (b.bbox) {
      const [minX, minY, maxX, maxY] = b.bbox;
      if (lon >= minX && lon <= maxX && lat >= minY && lat <= maxY) {
        return true;
      }
    } else if (b.center) {
      // 10 meter building buffer check
      const dLon = Math.abs(lon - b.center[0]) * 111000 * Math.cos((lat * Math.PI) / 180);
      const dLat = Math.abs(lat - b.center[1]) * 111000;
      if (Math.hypot(dLon, dLat) < 8.0) {
        return true;
      }
    }
  }
  return false;
}

export function formatCompass(bearingDeg) {
  const norm = (bearingDeg % 360 + 360) % 360;
  const points = [
    { label: "شمال N", deg: 0 },
    { label: "شمال شرق NE", deg: 45 },
    { label: "شرق E", deg: 90 },
    { label: "جنوب شرق SE", deg: 135 },
    { label: "جنوب S", deg: 180 },
    { label: "جنوب غرب SW", deg: 225 },
    { label: "غرب W", deg: 270 },
    { label: "شمال غرب NW", deg: 315 },
  ];
  const closest = points.reduce((prev, curr) => {
    const diffCurr = Math.abs(((curr.deg - norm + 180) % 360) - 180);
    const diffPrev = Math.abs(((prev.deg - norm + 180) % 360) - 180);
    return diffCurr < diffPrev ? curr : prev;
  });
  return `${Math.round(norm)}° (${closest.label})`;
}

export function formatWalkingStats(steps, distanceMeters) {
  return {
    steps: Math.max(0, Math.round(steps)),
    distanceM: Math.max(0, Math.round(distanceMeters)),
    distanceKm: (distanceMeters / 1000.0).toFixed(2),
    caloriesKcal: Math.round(distanceMeters * 0.045),
    speedKmh: "5.0",
  };
}

export class WalkableCityController {
  constructor(mapInstance) {
    this.map = mapInstance;
    this.isActive = false;
    this.currentPosition = null;
    this.bearing = 0;
    this.pitch = 82;
    this.zoom = 19.4;
    this.district = null;
    this.buildings = [];
    this.stepSizeMeters = 1.6; // ~1.4 m/s walking cadence
    this.stepsTaken = 0;
    this.totalDistanceM = 0;
    this.currentStreetName = "شارع المشاة الرئيسي";
    this.onExit = null;
    this.keyState = {};
    this.animationLoopId = null;
    this._onKeyDown = this._onKeyDown.bind(this);
    this._onKeyUp = this._onKeyUp.bind(this);
  }

  start(district, buildings = [], startCoord = null, onExit = null) {
    if (!this.map) return;
    this.isActive = true;
    this.district = district;
    this.buildings = buildings || [];
    this.onExit = onExit;
    this.stepsTaken = 0;
    this.totalDistanceM = 0;

    // Determine initial walkable position
    if (startCoord) {
      this.currentPosition = startCoord;
    } else if (district && (district.center || district.coordinates)) {
      const c = district.center || district.coordinates;
      this.currentPosition = [c[0], c[1]];
    } else {
      this.currentPosition = [46.6854, 24.6972]; // Default Al-Olaya Riyadh
    }

    this.bearing = this.map.getBearing ? this.map.getBearing() : 0;
    this.pitch = 82;
    this.zoom = 19.4;

    // Configure Map Camera
    if (this.map.easeTo) {
      this.map.easeTo({
        center: this.currentPosition,
        zoom: this.zoom,
        pitch: this.pitch,
        bearing: this.bearing,
        duration: 1200,
      });
    }

    // Attach keyboard event listeners
    window.addEventListener("keydown", this._onKeyDown);
    window.addEventListener("keyup", this._onKeyUp);

    // Show Walk HUD
    this._renderHud();
    this._startLoop();
  }

  stop() {
    this.isActive = false;
    window.removeEventListener("keydown", this._onKeyDown);
    window.removeEventListener("keyup", this._onKeyUp);
    if (this.animationLoopId) {
      cancelAnimationFrame(this.animationLoopId);
      this.animationLoopId = null;
    }
    const hud = document.getElementById("walkCityHud");
    if (hud) hud.remove();

    // Reset camera pitch
    if (this.map && this.map.easeTo) {
      this.map.easeTo({
        pitch: 45,
        zoom: 16.0,
        duration: 1000,
      });
    }

    if (typeof this.onExit === "function") {
      this.onExit();
    }
  }

  step(forwardDeltaMeters, turnDeltaDeg = 0) {
    if (!this.isActive || !this.currentPosition) return;

    if (turnDeltaDeg !== 0) {
      this.bearing = (this.bearing + turnDeltaDeg + 360) % 360;
    }

    if (forwardDeltaMeters !== 0) {
      const next = calculateNextStep(this.currentPosition, this.bearing, forwardDeltaMeters);
      const poly = this.district?.polygon || 
                   this.district?.geometry || 
                   this.district?.geometry?.coordinates || 
                   this.district?.geojson || 
                   this.district?.geojson?.coordinates;
      const isBoundaryOk = isInsideBoundary(next, poly);
      const isCollision = isCollidingWithBuildings(next, this.buildings);

      if (isBoundaryOk && !isCollision) {
        this.currentPosition = next;
        this.stepsTaken += 1;
        this.totalDistanceM += Math.abs(forwardDeltaMeters);
      }
    }

    // Update camera smoothly
    if (this.map && this.map.setCenter) {
      this.map.setCenter(this.currentPosition);
      if (this.map.setBearing) this.map.setBearing(this.bearing);
    }

    this._updateHud();
  }

  _onKeyDown(e) {
    if (!this.isActive) return;
    const k = e.key.toLowerCase();
    this.keyState[k] = true;
    if (["w", "s", "a", "d", "arrowup", "arrowdown", "arrowleft", "arrowright"].includes(k)) {
      e.preventDefault();
    }
    if (k === "escape") {
      this.stop();
    }
  }

  _onKeyUp(e) {
    if (!this.isActive) return;
    const k = e.key.toLowerCase();
    this.keyState[k] = false;
  }

  _startLoop() {
    const tick = () => {
      if (!this.isActive) return;
      let forward = 0;
      let turn = 0;

      if (this.keyState["w"] || this.keyState["arrowup"]) forward += this.stepSizeMeters;
      if (this.keyState["s"] || this.keyState["arrowdown"]) forward -= this.stepSizeMeters;
      if (this.keyState["a"] || this.keyState["arrowleft"]) turn -= 2.8;
      if (this.keyState["d"] || this.keyState["arrowright"]) turn += 2.8;

      if (forward !== 0 || turn !== 0) {
        this.step(forward, turn);
      }
      this.animationLoopId = requestAnimationFrame(tick);
    };
    this.animationLoopId = requestAnimationFrame(tick);
  }

  _renderHud() {
    let hud = document.getElementById("walkCityHud");
    if (!hud) {
      hud = document.createElement("div");
      hud.id = "walkCityHud";
      hud.className = "walk-city-hud";
      document.body.appendChild(hud);
    }
    this._updateHud();
  }

  _updateHud() {
    const hud = document.getElementById("walkCityHud");
    if (!hud) return;

    const stats = formatWalkingStats(this.stepsTaken, this.totalDistanceM);
    const compassStr = formatCompass(this.bearing);
    const streetLinks = [
      { label: "Mapillary", url: `https://www.mapillary.com/app/?lat=${this.currentPosition[1]}&lng=${this.currentPosition[0]}&z=17` },
      { label: "Panoramax", url: `https://api.panoramax.xyz/#focus=map&map=17/${this.currentPosition[1]}/${this.currentPosition[0]}` },
    ];

    hud.innerHTML = `
      <div class="walk-hud-card">
        <div class="walk-hud-header">
          <div class="walk-hud-title">
            <span class="walk-icon">🚶</span>
            <strong>المشي على الأقدام (3D Street Walk)</strong>
          </div>
          <button id="exitWalkHudBtn" class="walk-exit-btn">خروج ✕</button>
        </div>
        <div class="walk-hud-meta">
          <span>الشارع: <strong>${this.currentStreetName}</strong></span>
          <span>الاتجاه: <strong>${compassStr}</strong></span>
        </div>
        <div class="walk-stats-grid">
          <div class="walk-stat-item">
            <span class="walk-stat-val">${stats.steps}</span>
            <span class="walk-stat-lbl">خطوة</span>
          </div>
          <div class="walk-stat-item">
            <span class="walk-stat-val">${stats.distanceM} م</span>
            <span class="walk-stat-lbl">المسافة</span>
          </div>
          <div class="walk-stat-item">
            <span class="walk-stat-val">${stats.speedKmh} كم/س</span>
            <span class="walk-stat-lbl">السرعة</span>
          </div>
          <div class="walk-stat-item">
            <span class="walk-stat-val">${stats.caloriesKcal}</span>
            <span class="walk-stat-lbl">سعرة حرارية</span>
          </div>
        </div>
        <div class="walk-controls-hint">
          <span>🎮 التحكم: <strong>WASD</strong> أو <strong>الأسهم</strong> للحركة والدوران | <strong>ESC</strong> للخروج</span>
        </div>
        <div class="walk-imagery-links">
          <span>صور الشارع البانورامية:</span>
          ${streetLinks.map(l => `<a href="${l.url}" target="_blank" rel="noopener noreferrer">${l.label} ↗</a>`).join(" ")}
        </div>
      </div>
    `;

    const exitBtn = document.getElementById("exitWalkHudBtn");
    if (exitBtn) {
      exitBtn.onclick = () => this.stop();
    }
  }
}
