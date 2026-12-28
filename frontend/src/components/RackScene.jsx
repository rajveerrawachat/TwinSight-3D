import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Grid, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import { UNIT_IDS } from "../hooks/useTelemetry.js";

/* Personal Brand Palette (exact hexes from brand PDF) */
const BRAND = {
  ivory: "#F7F4ED",
  marineNavy: "#172A3A",
  skyBlue: "#B9DCEB",
  dustyPink: "#D9A9B7",
  sandBeige: "#D8C3A5",
  mutedOlive: "#7C8464",
  nearBlack: "#171717",
  burgundy: "#6B2638",
};

const STATUS_HEX = {
  NORMAL: "#A3B382",   // Luminous tint of Muted Olive (#7C8464)
  WARNING: "#D8C3A5",  // Sand Beige
  FAULT: "#C84B68",    // Luminous tint of Burgundy (#6B2638)
  STALE: "#D9A9B7",    // Dusty Pink
  IDLE: "#B9DCEB",     // Soft Sky Blue
};

const SLOT_SPACING = 0.52;
const BASE_Y = 0.48;
const RACK_W = 2.15;
const RACK_D = 1.48;
const RACK_H = UNIT_IDS.length * SLOT_SPACING + 0.52;
const RACK_TOP_Y = BASE_Y + (UNIT_IDS.length - 1) * SLOT_SPACING + 0.34;

// 3 interconnected racks + single PDU/Core Switch tower feeding a single Data & Electricity bus
const RACK_X = {
  R2: -2.95, // Compute Peer (simulated)
  R1: 0.0,   // Primary Live Twin (OpenCV / FastAPI U01-U08)
  R3: 2.95,  // Storage/Edge Peer (simulated)
};
const TOWER_X = -5.05;
const DATA_BUS_Y = RACK_TOP_Y + 1.48;
const POWER_BUS_Y = RACK_TOP_Y + 0.92;
const DATA_BUS_Z = -0.35;
const POWER_BUS_Z = -0.62;

// Shared module-level geometries (zero allocations inside useFrame)
const GEO_BLADE_BODY = new THREE.BoxGeometry(1.88, 0.41, 1.28);
const GEO_BEZEL = new THREE.BoxGeometry(1.92, 0.42, 0.055);
const GEO_VENT = new THREE.BoxGeometry(0.54, 0.22, 0.02);
const GEO_LED = new THREE.SphereGeometry(0.052, 16, 16);
const GEO_LED_PWR = new THREE.SphereGeometry(0.031, 12, 12);
const GEO_HALO = new THREE.RingGeometry(0.075, 0.104, 22);
const GEO_STALE_FRAME = new THREE.BoxGeometry(1.98, 0.46, 0.03);
const GEO_FAN_HUB = new THREE.CylinderGeometry(0.095, 0.095, 0.02, 14);
const GEO_FAN_BLADE = new THREE.BoxGeometry(0.155, 0.022, 0.015);
const GEO_LABEL = new THREE.PlaneGeometry(0.42, 0.18);
const GEO_HEADER_SIGN = new THREE.PlaneGeometry(1.56, 0.34);
const GEO_BUS_SIGN = new THREE.PlaneGeometry(1.85, 0.32);
const GEO_POST = new THREE.BoxGeometry(0.095, RACK_H, 0.095);
const GEO_RAIL_ROD = new THREE.CylinderGeometry(0.024, 0.024, RACK_H + 0.16, 14);
const GEO_SCREW = new THREE.CylinderGeometry(0.017, 0.017, RACK_H + 0.16, 12);
const GEO_POD_BODY = new THREE.BoxGeometry(0.28, 0.25, 0.26);
const GEO_POD_LENS = new THREE.CylinderGeometry(0.064, 0.076, 0.12, 20);
const GEO_SCAN_BEAM = new THREE.ConeGeometry(0.32, 0.96, 22, 1, true);
const GEO_PULSE_POWER = new THREE.SphereGeometry(0.092, 14, 14);
const GEO_PULSE_DATA = new THREE.BoxGeometry(0.19, 0.088, 0.088);
const GEO_PORT_BOX = new THREE.BoxGeometry(0.26, 0.18, 0.26);

// Shared brand PBR materials
const MAT_FRAME = new THREE.MeshStandardMaterial({
  color: "#22384c",
  metalness: 0.62,
  roughness: 0.34,
});
const MAT_CHASSIS = new THREE.MeshStandardMaterial({
  color: "#1b2836",
  metalness: 0.45,
  roughness: 0.5,
});
const MAT_BEZEL = new THREE.MeshStandardMaterial({
  color: "#263b4f",
  metalness: 0.52,
  roughness: 0.38,
});
const MAT_VENT = new THREE.MeshStandardMaterial({
  color: "#121820",
  metalness: 0.25,
  roughness: 0.85,
});
const MAT_IVORY_TRIM = new THREE.MeshStandardMaterial({
  color: BRAND.ivory,
  metalness: 0.25,
  roughness: 0.42,
});
const MAT_SAND_METAL = new THREE.MeshStandardMaterial({
  color: BRAND.sandBeige,
  metalness: 0.72,
  roughness: 0.28,
});
const MAT_POWER_CONDUIT = new THREE.MeshStandardMaterial({
  color: "#C4A882",
  emissive: "#A48458",
  emissiveIntensity: 0.14,
  metalness: 0.52,
  roughness: 0.34,
});
const MAT_DATA_CONDUIT = new THREE.MeshStandardMaterial({
  color: "#7EB5CE",
  emissive: "#4F8AA6",
  emissiveIntensity: 0.12,
  transparent: true,
  opacity: 0.82,
  metalness: 0.25,
  roughness: 0.22,
});
const MAT_PULSE_POWER = new THREE.MeshBasicMaterial({
  color: "#7C5625",
  toneMapped: false,
});
const MAT_PULSE_DATA = new THREE.MeshBasicMaterial({
  color: "#1B5875",
  toneMapped: false,
});
const MAT_PULSE_ALERT = new THREE.MeshBasicMaterial({
  color: "#6B2638",
  toneMapped: false,
});

function makeLabelTexture(text, subText = "", accent = BRAND.marineNavy, w = 256, h = 76) {
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.fillStyle = BRAND.ivory;
    ctx.fillRect(0, 0, w, h);
    ctx.strokeStyle = accent;
    ctx.lineWidth = 4;
    ctx.strokeRect(2, 2, w - 4, h - 4);
    ctx.fillStyle = BRAND.marineNavy;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    if (subText) {
      ctx.font = `700 ${Math.round(h * 0.34)}px Inter, sans-serif`;
      ctx.fillText(text, w / 2, h * 0.38);
      ctx.fillStyle = accent;
      ctx.font = `700 ${Math.round(h * 0.22)}px Inter, sans-serif`;
      ctx.fillText(subText, w / 2, h * 0.73);
    } else {
      ctx.font = `700 ${Math.round(h * 0.5)}px Inter, sans-serif`;
      ctx.fillText(text, w / 2, h / 2 + 2);
    }
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

function getEffectiveStatus(unit) {
  if (!unit) return "IDLE";
  if (unit.stale) return "STALE";
  return unit.status || "NORMAL";
}

function ServerBlade({
  unitId,
  slot,
  unit,
  isFocused,
  isInteractive,
  onSelect,
  reducedMotion,
  peerBias,
}) {
  const groupRef = useRef(null);
  const ledMatRef = useRef(null);
  const pwrMatRef = useRef(null);
  const haloMatRef = useRef(null);
  const staleMatRef = useRef(null);
  const fanRef = useRef(null);
  const phaseRef = useRef(slot * 0.7 + peerBias);
  const unitRef = useRef(unit);
  unitRef.current = unit;

  const y = BASE_Y + (slot - 1) * SLOT_SPACING;
  const labelTex = useMemo(
    () => makeLabelTexture(unitId, "", isInteractive ? "#2B6782" : "#8F6C3D", 148, 62),
    [unitId, isInteractive]
  );

  useEffect(() => () => labelTex.dispose(), [labelTex]);

  useFrame((_, rawDelta) => {
    const delta = Math.min(rawDelta, 0.1);
    const u = unitRef.current;
    const status = isInteractive ? getEffectiveStatus(u) : u?.peerStatus || "NORMAL";
    const colorHex = STATUS_HEX[status] || STATUS_HEX.IDLE;
    const blinkHz = u?.blink_hz || 0;
    const vibEnergy = u?.vib_energy || 0;
    const temp = u?.temp_c || 34;

    phaseRef.current += delta;
    const t = phaseRef.current;

    if (ledMatRef.current) {
      ledMatRef.current.color.set(colorHex);
      ledMatRef.current.emissive.set(colorHex);
      let intensity = status === "IDLE" ? 0.35 : 1.5;
      if (!reducedMotion) {
        if (status === "FAULT") {
          const hz = Math.max(blinkHz, 3.0);
          intensity = 0.4 + 2.5 * (0.5 + 0.5 * Math.sin(t * hz * Math.PI * 2));
        } else if (status === "WARNING") {
          const hz = Math.max(blinkHz, 1.2);
          intensity = 0.55 + 1.45 * (0.5 + 0.5 * Math.sin(t * hz * Math.PI * 2));
        } else if (status === "STALE") {
          intensity = 0.45 + 1.15 * (0.5 + 0.5 * Math.sin(t * 2.2));
        } else if (isInteractive && blinkHz > 0.1) {
          intensity = 0.8 + 0.75 * (0.5 + 0.5 * Math.sin(t * blinkHz * Math.PI * 2));
        } else if (!isInteractive) {
          intensity = 0.9 + 0.45 * (0.5 + 0.5 * Math.sin(t * 1.1));
        }
      }
      ledMatRef.current.emissiveIntensity = intensity;
    }

    if (pwrMatRef.current) {
      const pwrOn = !isInteractive || (u && !u.stale);
      pwrMatRef.current.emissive.set(pwrOn ? BRAND.skyBlue : BRAND.marineNavy);
      pwrMatRef.current.emissiveIntensity = pwrOn ? 1.05 : 0.1;
    }

    if (haloMatRef.current) {
      haloMatRef.current.color.set(colorHex);
      haloMatRef.current.opacity =
        status === "FAULT" || status === "STALE" ? 0.82 : status === "WARNING" ? 0.52 : 0.22;
    }

    if (staleMatRef.current) {
      staleMatRef.current.opacity =
        status === "STALE"
          ? 0.5 + 0.25 * (reducedMotion ? 1 : Math.sin(t * 3.0))
          : isFocused
          ? 0.36
          : 0.0;
      staleMatRef.current.color.set(status === "STALE" ? BRAND.dustyPink : BRAND.skyBlue);
    }

    if (fanRef.current && !reducedMotion) {
      const rpm = status === "STALE" ? 0.4 : 2.3 + Math.max(0, temp - 30) * 0.2;
      fanRef.current.rotation.z -= delta * rpm;
    }

    if (groupRef.current) {
      if (isInteractive && !reducedMotion && !u?.stale && vibEnergy >= 0.35) {
        const amp = Math.min(0.016, vibEnergy * 0.016);
        const f = Math.min(15, Math.max(2, u?.vib_peak_hz || 5));
        groupRef.current.position.x = Math.sin(t * f * Math.PI * 2) * amp;
      } else {
        groupRef.current.position.x = 0;
      }
    }
  });

  return (
    <group
      ref={groupRef}
      position={[0, y, 0]}
      onClick={
        isInteractive
          ? (e) => {
              e.stopPropagation();
              onSelect(unitId);
            }
          : undefined
      }
      onPointerOver={
        isInteractive
          ? () => {
              document.body.style.cursor = "pointer";
            }
          : undefined
      }
      onPointerOut={
        isInteractive
          ? () => {
              document.body.style.cursor = "auto";
            }
          : undefined
      }
    >
      <mesh geometry={GEO_BLADE_BODY} material={MAT_CHASSIS} castShadow receiveShadow />
      <mesh geometry={GEO_BEZEL} material={MAT_BEZEL} position={[0, 0, 0.66]} />
      <mesh geometry={GEO_STALE_FRAME} position={[0, 0, 0.68]}>
        <meshBasicMaterial ref={staleMatRef} transparent opacity={0} wireframe />
      </mesh>
      <mesh geometry={GEO_VENT} material={MAT_VENT} position={[-0.18, 0, 0.695]} />
      <group ref={fanRef} position={[0.36, 0, 0.7]}>
        <mesh geometry={GEO_FAN_HUB} material={MAT_VENT} rotation={[Math.PI / 2, 0, 0]} />
        <mesh geometry={GEO_FAN_BLADE} material={MAT_FRAME} rotation={[0, 0, 0]} />
        <mesh geometry={GEO_FAN_BLADE} material={MAT_FRAME} rotation={[0, 0, Math.PI / 2]} />
      </group>
      <mesh geometry={GEO_LED_PWR} position={[0.6, 0.08, 0.7]}>
        <meshStandardMaterial ref={pwrMatRef} color="#172A3A" emissive={BRAND.skyBlue} emissiveIntensity={0.9} />
      </mesh>
      <mesh geometry={GEO_LED} position={[0.78, 0, 0.7]}>
        <meshStandardMaterial
          ref={ledMatRef}
          color={STATUS_HEX.IDLE}
          emissive={STATUS_HEX.IDLE}
          emissiveIntensity={0.5}
          toneMapped={false}
        />
      </mesh>
      <mesh geometry={GEO_HALO} position={[0.78, 0, 0.692]}>
        <meshBasicMaterial ref={haloMatRef} transparent opacity={0.22} side={THREE.DoubleSide} />
      </mesh>
      <mesh geometry={GEO_LABEL} position={[-0.72, 0, 0.698]}>
        <meshBasicMaterial map={labelTex} />
      </mesh>
    </group>
  );
}

function InspectionRail({ targetSlot, targetStatus }) {
  const podRef = useRef(null);
  const beamMatRef = useRef(null);
  const railLightRef = useRef(null);
  const railYRef = useRef(BASE_Y + (targetSlot - 1) * SLOT_SPACING);

  useFrame((_, rawDelta) => {
    const delta = Math.min(rawDelta, 0.1);
    const targetY = BASE_Y + (targetSlot - 1) * SLOT_SPACING;
    const alpha = 1 - Math.exp(-6 * delta);
    railYRef.current += (targetY - railYRef.current) * alpha;

    if (podRef.current) {
      podRef.current.position.y = railYRef.current;
    }
    const accent = STATUS_HEX[targetStatus] || BRAND.skyBlue;
    if (beamMatRef.current) beamMatRef.current.color.set(accent);
    if (railLightRef.current) railLightRef.current.color.set(accent);
  });

  const railX = RACK_W / 2 + 0.24;
  const centerY = BASE_Y + ((UNIT_IDS.length - 1) * SLOT_SPACING) / 2;

  return (
    <group>
      <mesh geometry={GEO_RAIL_ROD} material={MAT_IVORY_TRIM} position={[railX, centerY, 0.84]} />
      <mesh geometry={GEO_RAIL_ROD} material={MAT_IVORY_TRIM} position={[railX + 0.18, centerY, 0.84]} />
      <mesh geometry={GEO_SCREW} material={MAT_SAND_METAL} position={[railX + 0.09, centerY, 0.84]} />
      <mesh position={[railX + 0.06, BASE_Y - 0.31, 0.75]} material={MAT_FRAME}>
        <boxGeometry args={[0.46, 0.1, 0.36]} />
      </mesh>
      <mesh position={[railX + 0.06, RACK_TOP_Y - 0.03, 0.75]} material={MAT_FRAME}>
        <boxGeometry args={[0.46, 0.1, 0.36]} />
      </mesh>
      <group ref={podRef} position={[railX + 0.05, railYRef.current, 0.9]}>
        <mesh geometry={GEO_POD_BODY} material={MAT_BEZEL} castShadow />
        <mesh geometry={GEO_POD_LENS} material={MAT_IVORY_TRIM} position={[-0.19, 0, 0]} rotation={[0, 0, Math.PI / 2]} />
        <mesh position={[-0.255, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
          <circleGeometry args={[0.048, 18]} />
          <meshBasicMaterial color={BRAND.marineNavy} />
        </mesh>
        <mesh geometry={GEO_SCAN_BEAM} position={[-0.72, 0, -0.07]} rotation={[0, 0.12, -Math.PI / 2]}>
          <meshBasicMaterial
            ref={beamMatRef}
            color={BRAND.skyBlue}
            transparent
            opacity={0.12}
            side={THREE.DoubleSide}
            depthWrite={false}
          />
        </mesh>
        <pointLight ref={railLightRef} position={[-0.4, 0, 0.1]} intensity={1.7} distance={2.3} />
      </group>
    </group>
  );
}

function RackEnclosure({ title, subtitle, accentColor }) {
  const centerY = BASE_Y + ((UNIT_IDS.length - 1) * SLOT_SPACING) / 2;
  const hw = RACK_W / 2 - 0.045;
  const hd = RACK_D / 2 - 0.045;
  const headerTex = useMemo(
    () => makeLabelTexture(title, subtitle, accentColor, 320, 74),
    [title, subtitle, accentColor]
  );
  useEffect(() => () => headerTex.dispose(), [headerTex]);

  return (
    <group>
      <mesh geometry={GEO_POST} material={MAT_FRAME} position={[-hw, centerY, hd]} castShadow />
      <mesh geometry={GEO_POST} material={MAT_FRAME} position={[hw, centerY, hd]} castShadow />
      <mesh geometry={GEO_POST} material={MAT_FRAME} position={[-hw, centerY, -hd]} castShadow />
      <mesh geometry={GEO_POST} material={MAT_FRAME} position={[hw, centerY, -hd]} castShadow />
      <mesh position={[0, 0.1, 0]} material={MAT_FRAME} receiveShadow>
        <boxGeometry args={[RACK_W + 0.14, 0.2, RACK_D + 0.14]} />
      </mesh>
      <mesh position={[0, RACK_H - 0.04, 0]} material={MAT_FRAME}>
        <boxGeometry args={[RACK_W + 0.1, 0.16, RACK_D + 0.1]} />
      </mesh>
      <mesh position={[0, centerY, -hd - 0.03]} material={MAT_VENT}>
        <boxGeometry args={[RACK_W - 0.06, RACK_H - 0.2, 0.05]} />
      </mesh>
      {/* Top-of-Rack Data & Power Manifold Boxes */}
      <mesh geometry={GEO_PORT_BOX} material={MAT_POWER_CONDUIT} position={[-0.36, RACK_H + 0.1, POWER_BUS_Z]} />
      <mesh geometry={GEO_PORT_BOX} material={MAT_DATA_CONDUIT} position={[0.36, RACK_H + 0.1, DATA_BUS_Z]} />
      {/* Rack Header Sign (cleanly on front upper beam, unobstructed by overhead buses) */}
      <mesh geometry={GEO_HEADER_SIGN} position={[0, RACK_H - 0.02, hd + 0.1]}>
        <meshBasicMaterial map={headerTex} />
      </mesh>
    </group>
  );
}

const _tmpTangent = new THREE.Vector3();

function FlowStream({ curve, count, speed, geometry, material, reducedMotion, reverse = false }) {
  const meshRefs = useRef([]);

  useFrame(({ clock }) => {
    const tBase = reducedMotion ? 0.35 : clock.elapsedTime * speed;
    for (let i = 0; i < count; i++) {
      const m = meshRefs.current[i];
      if (!m) continue;
      let u = (tBase + i / count) % 1;
      if (reverse) u = 1 - u;
      curve.getPointAt(u, m.position);
      curve.getTangentAt(u, _tmpTangent);
      m.lookAt(
        m.position.x + _tmpTangent.x,
        m.position.y + _tmpTangent.y,
        m.position.z + _tmpTangent.z
      );
    }
  });

  return (
    <group>
      {Array.from({ length: count }).map((_, idx) => (
        <mesh
          key={idx}
          ref={(el) => {
            meshRefs.current[idx] = el;
          }}
          geometry={geometry}
          material={material}
        />
      ))}
    </group>
  );
}

function SharedBusAndTower({
  showPowerFlow,
  showDataFlow,
  clusterPowerFactor,
  hasFault,
  reducedMotion,
}) {
  const towerTex = useMemo(
    () => makeLabelTexture("BUS HUB", "PDU · CORE SW", "#7C5625", 220, 80),
    []
  );
  const busTex = useMemo(
    () => makeLabelTexture("SHARED DATA & POWER BUS", "SINGLE BACKBONE TRUNK", "#2B6782", 512, 84),
    []
  );
  useEffect(() => {
    return () => {
      towerTex.dispose();
      busTex.dispose();
    };
  }, [towerTex, busTex]);

  const curves = useMemo(() => {
    // Exact piecewise-linear CurvePath so pulses glide dead-center along cylindrical pipes (zero overshoot!)
    const makeBusDrop = (x, busY, busZ, topPortXOffset) => {
      const p0 = new THREE.Vector3(TOWER_X, busY * 0.45, busZ);
      const p1 = new THREE.Vector3(TOWER_X, busY, busZ);
      const p2 = new THREE.Vector3(x + topPortXOffset, busY, busZ);
      const p3 = new THREE.Vector3(x + topPortXOffset, RACK_H + 0.1, busZ);
      const path = new THREE.CurvePath();
      path.add(new THREE.LineCurve3(p0, p1));
      path.add(new THREE.LineCurve3(p1, p2));
      path.add(new THREE.LineCurve3(p2, p3));
      return path;
    };

    const makeStraightLink = (x0, x1) => {
      const path = new THREE.CurvePath();
      path.add(
        new THREE.LineCurve3(
          new THREE.Vector3(x0, 2.28, -0.2),
          new THREE.Vector3(x1, 2.28, -0.2)
        )
      );
      return path;
    };

    const powerR2 = makeBusDrop(RACK_X.R2, POWER_BUS_Y, POWER_BUS_Z, -0.36);
    const powerR1 = makeBusDrop(RACK_X.R1, POWER_BUS_Y, POWER_BUS_Z, -0.36);
    const powerR3 = makeBusDrop(RACK_X.R3, POWER_BUS_Y, POWER_BUS_Z, -0.36);

    const dataR2 = makeBusDrop(RACK_X.R2, DATA_BUS_Y, DATA_BUS_Z, 0.36);
    const dataR1 = makeBusDrop(RACK_X.R1, DATA_BUS_Y, DATA_BUS_Z, 0.36);
    const dataR3 = makeBusDrop(RACK_X.R3, DATA_BUS_Y, DATA_BUS_Z, 0.36);

    const link21 = makeStraightLink(RACK_X.R2 + RACK_W / 2, RACK_X.R1 - RACK_W / 2);
    const link13 = makeStraightLink(RACK_X.R1 + RACK_W / 2, RACK_X.R3 - RACK_W / 2);

    return { powerR2, powerR1, powerR3, dataR2, dataR1, dataR3, link21, link13 };
  }, []);

  const busSpan = RACK_X.R3 + 0.55 - (TOWER_X - 0.1);
  const busMidX = (RACK_X.R3 + 0.55 + TOWER_X - 0.1) / 2;
  const pwrSpeed = 0.24 * clusterPowerFactor;
  const dataSpeed = hasFault ? 0.52 : 0.34;

  return (
    <group>
      {/* Core PDU + Switch Ingress Substation Tower */}
      <group position={[TOWER_X, 0, -0.46]}>
        <mesh position={[0, 2.35, 0]} material={MAT_FRAME} castShadow receiveShadow>
          <boxGeometry args={[0.92, 4.7, 1.05]} />
        </mesh>
        <mesh position={[0, 2.35, 0.54]} material={MAT_VENT}>
          <boxGeometry args={[0.72, 3.8, 0.04]} />
        </mesh>
        {/* Glowing power & data intake bars */}
        <mesh position={[-0.2, 2.2, 0.57]} material={MAT_POWER_CONDUIT}>
          <boxGeometry args={[0.1, 3.2, 0.04]} />
        </mesh>
        <mesh position={[0.2, 2.2, 0.57]} material={MAT_DATA_CONDUIT}>
          <boxGeometry args={[0.1, 3.2, 0.04]} />
        </mesh>
        {/* Top Bus Riser Columns */}
        <mesh position={[0, (POWER_BUS_Y + 4.7) / 2 - 0.02, -0.16]} material={MAT_POWER_CONDUIT}>
          <cylinderGeometry args={[0.075, 0.075, POWER_BUS_Y - 4.5, 16]} />
        </mesh>
        <mesh position={[0, (DATA_BUS_Y + 4.7) / 2 - 0.02, 0.11]} material={MAT_DATA_CONDUIT}>
          <cylinderGeometry args={[0.068, 0.068, DATA_BUS_Y - 4.5, 16]} />
        </mesh>
        <mesh position={[0, 4.25, 0.57]}>
          <planeGeometry args={[0.8, 0.32]} />
          <meshBasicMaterial map={towerTex} />
        </mesh>
      </group>

      {/* Single Overhead Main ELECTRICITY Bus Trunk (Sand Beige #D8C3A5) */}
      <mesh position={[busMidX, POWER_BUS_Y, POWER_BUS_Z]} rotation={[0, 0, Math.PI / 2]} material={MAT_POWER_CONDUIT}>
        <cylinderGeometry args={[0.068, 0.068, busSpan, 18]} />
      </mesh>
      {/* Single Overhead Main DATA Bus Trunk (Soft Sky Blue #B9DCEB) */}
      <mesh position={[busMidX, DATA_BUS_Y, DATA_BUS_Z]} rotation={[0, 0, Math.PI / 2]} material={MAT_DATA_CONDUIT}>
        <cylinderGeometry args={[0.062, 0.062, busSpan, 18]} />
      </mesh>

      {/* Overhead Bus Signboard */}
      <mesh geometry={GEO_BUS_SIGN} position={[0, DATA_BUS_Y + 0.44, DATA_BUS_Z + 0.05]}>
        <meshBasicMaterial map={busTex} />
      </mesh>

      {/* Vertical feeder drops into each rack (Power + Data) */}
      {Object.values(RACK_X).map((rx) => (
        <group key={rx}>
          <mesh
            position={[rx - 0.36, (POWER_BUS_Y + RACK_H + 0.1) / 2, POWER_BUS_Z]}
            material={MAT_POWER_CONDUIT}
          >
            <cylinderGeometry args={[0.04, 0.04, POWER_BUS_Y - (RACK_H + 0.1), 12]} />
          </mesh>
          <mesh
            position={[rx + 0.36, (DATA_BUS_Y + RACK_H + 0.1) / 2, DATA_BUS_Z]}
            material={MAT_DATA_CONDUIT}
          >
            <cylinderGeometry args={[0.036, 0.036, DATA_BUS_Y - (RACK_H + 0.1), 12]} />
          </mesh>
        </group>
      ))}

      {/* Physical Inter-Rack Horizontal Fiber Links */}
      <mesh position={[(RACK_X.R2 + RACK_X.R1) / 2, 2.28, -0.2]} rotation={[0, 0, Math.PI / 2]} material={MAT_DATA_CONDUIT}>
        <cylinderGeometry args={[0.026, 0.026, Math.abs(RACK_X.R1 - RACK_X.R2) - RACK_W + 0.12, 12]} />
      </mesh>
      <mesh position={[(RACK_X.R1 + RACK_X.R3) / 2, 2.28, -0.2]} rotation={[0, 0, Math.PI / 2]} material={MAT_DATA_CONDUIT}>
        <cylinderGeometry args={[0.026, 0.026, Math.abs(RACK_X.R3 - RACK_X.R1) - RACK_W + 0.12, 12]} />
      </mesh>

      {/* Animated Electricity Pulses (Hub -> Single Bus -> All 3 Racks) */}
      {showPowerFlow && (
        <>
          <FlowStream curve={curves.powerR2} count={3} speed={pwrSpeed * 0.92} geometry={GEO_PULSE_POWER} material={MAT_PULSE_POWER} reducedMotion={reducedMotion} />
          <FlowStream curve={curves.powerR1} count={4} speed={pwrSpeed} geometry={GEO_PULSE_POWER} material={MAT_PULSE_POWER} reducedMotion={reducedMotion} />
          <FlowStream curve={curves.powerR3} count={3} speed={pwrSpeed * 0.88} geometry={GEO_PULSE_POWER} material={MAT_PULSE_POWER} reducedMotion={reducedMotion} />
        </>
      )}

      {/* Animated Bidirectional Data Packets + Fault Telemetry Burst */}
      {showDataFlow && (
        <>
          <FlowStream curve={curves.dataR2} count={3} speed={dataSpeed * 0.9} geometry={GEO_PULSE_DATA} material={MAT_PULSE_DATA} reducedMotion={reducedMotion} />
          <FlowStream
            curve={curves.dataR1}
            count={hasFault ? 6 : 4}
            speed={dataSpeed}
            geometry={GEO_PULSE_DATA}
            material={hasFault ? MAT_PULSE_ALERT : MAT_PULSE_DATA}
            reducedMotion={reducedMotion}
            reverse={hasFault}
          />
          <FlowStream curve={curves.dataR3} count={3} speed={dataSpeed * 0.85} geometry={GEO_PULSE_DATA} material={MAT_PULSE_DATA} reducedMotion={reducedMotion} />
          <FlowStream curve={curves.link21} count={2} speed={0.55} geometry={GEO_PULSE_DATA} material={MAT_PULSE_DATA} reducedMotion={reducedMotion} />
          <FlowStream curve={curves.link13} count={2} speed={0.52} geometry={GEO_PULSE_DATA} material={MAT_PULSE_DATA} reducedMotion={reducedMotion} reverse />
        </>
      )}
    </group>
  );
}

function CameraController({ cameraPreset, resetCounter }) {
  const controlsRef = useRef(null);
  const { camera } = useThree();
  const goalPos = useRef(new THREE.Vector3(1.6, 4.7, 19.2));
  const goalTarget = useRef(new THREE.Vector3(-0.75, 2.95, -0.2));
  const animating = useRef(false);

  useEffect(() => {
    if (cameraPreset === "r1") {
      goalPos.current.set(3.2, 2.9, 6.9);
      goalTarget.current.set(0.18, 2.32, 0);
    } else {
      goalPos.current.set(1.6, 4.7, 19.2);
      goalTarget.current.set(-0.75, 2.95, -0.2);
    }
    animating.current = true;
  }, [cameraPreset, resetCounter]);

  useFrame((_, rawDelta) => {
    if (!animating.current) return;
    const alpha = 1 - Math.exp(-5 * Math.min(rawDelta, 0.1));
    camera.position.lerp(goalPos.current, alpha);
    if (controlsRef.current) {
      controlsRef.current.target.lerp(goalTarget.current, alpha);
      controlsRef.current.update();
    }
    if (camera.position.distanceTo(goalPos.current) < 0.04) {
      animating.current = false;
    }
  });

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      target={[-0.75, 2.95, -0.2]}
      minDistance={3.2}
      maxDistance={26}
      maxPolarAngle={Math.PI * 0.49}
      onStart={() => {
        animating.current = false;
      }}
    />
  );
}

export default function RackScene({
  unitsMap,
  targetSlot,
  focusedUnitId,
  onSelectUnit,
  cameraPreset,
  resetCounter,
  reducedMotion,
  showPowerFlow,
  showDataFlow,
}) {
  const targetUnit = unitsMap[`U${String(targetSlot).padStart(2, "0")}`];
  const targetStatus = getEffectiveStatus(targetUnit);

  const liveUnits = Object.values(unitsMap);
  const totalPowerW = liveUnits.reduce((acc, u) => acc + (u?.power_w || 0), 0);
  const clusterPowerFactor = Math.max(0.65, Math.min(2.0, totalPowerW / 1600 || 1.0));
  const hasFault = liveUnits.some((u) => !u?.stale && u?.status === "FAULT");

  return (
    <Canvas
      shadows
      dpr={[1, 2]}
      camera={{ position: [1.6, 4.7, 19.2], fov: 39 }}
      aria-label="Interactive 3D Digital Twin with three interconnected server racks, single shared Data and Electricity buses, and animated flow simulation"
    >
      <color attach="background" args={[BRAND.ivory]} />
      <fog attach="fog" args={[BRAND.ivory, 22, 42]} />
      <ambientLight intensity={1.15} color={BRAND.ivory} />
      <directionalLight position={[6, 12, 9]} intensity={1.6} color="#FFFFFF" castShadow />
      <directionalLight position={[-7, 7, 5]} intensity={0.65} color={BRAND.skyBlue} />
      <directionalLight position={[0, 4, -8]} intensity={0.45} color={BRAND.sandBeige} />

      {/* Subtle shadow-receiving floor plane on Ivory studio backdrop */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.005, 0]} receiveShadow>
        <planeGeometry args={[50, 50]} />
        <shadowMaterial transparent opacity={0.14} color={BRAND.marineNavy} />
      </mesh>

      {/* Peer Rack R2 (Left — Simulated Cluster Node) */}
      <group position={[RACK_X.R2, 0, 0]}>
        <RackEnclosure title="RACK 02" subtitle="COMPUTE PEER · SIM" accentColor="#8F6C3D" />
        {UNIT_IDS.map((_, idx) => (
          <ServerBlade
            key={`B${idx}`}
            unitId={`B0${idx + 1}`}
            slot={idx + 1}
            unit={{ peerStatus: hasFault && idx === 5 ? "WARNING" : "NORMAL", temp_c: 36 + idx * 0.8 }}
            isFocused={false}
            isInteractive={false}
            onSelect={onSelectUnit}
            reducedMotion={reducedMotion}
            peerBias={1.3}
          />
        ))}
      </group>

      {/* Primary Live Rack R1 (Center — Driven by OpenCV + FastAPI WS) */}
      <group position={[RACK_X.R1, 0, 0]}>
        <RackEnclosure title="RACK 01" subtitle="LIVE OPENCV TWIN" accentColor="#2B6782" />
        {UNIT_IDS.map((uid, idx) => (
          <ServerBlade
            key={uid}
            unitId={uid}
            slot={idx + 1}
            unit={unitsMap[uid]}
            isFocused={focusedUnitId === uid}
            isInteractive
            onSelect={onSelectUnit}
            reducedMotion={reducedMotion}
            peerBias={0}
          />
        ))}
        <InspectionRail targetSlot={targetSlot} targetStatus={targetStatus} />
      </group>

      {/* Peer Rack R3 (Right — Simulated Storage/Edge Node) */}
      <group position={[RACK_X.R3, 0, 0]}>
        <RackEnclosure title="RACK 03" subtitle="STORAGE PEER · SIM" accentColor="#8F6C3D" />
        {UNIT_IDS.map((_, idx) => (
          <ServerBlade
            key={`C${idx}`}
            unitId={`C0${idx + 1}`}
            slot={idx + 1}
            unit={{ peerStatus: "NORMAL", temp_c: 33 + idx * 0.6 }}
            isFocused={false}
            isInteractive={false}
            onSelect={onSelectUnit}
            reducedMotion={reducedMotion}
            peerBias={2.6}
          />
        ))}
      </group>

      {/* Single Shared Electricity Bus + Data Bus + Core Hub Tower */}
      <SharedBusAndTower
        showPowerFlow={showPowerFlow}
        showDataFlow={showDataFlow}
        clusterPowerFactor={clusterPowerFactor}
        hasFault={hasFault}
        reducedMotion={reducedMotion}
      />

      <Grid
        position={[0, 0, 0]}
        args={[32, 32]}
        cellSize={0.8}
        cellThickness={0.5}
        cellColor="#d8d1c2"
        sectionSize={3.2}
        sectionThickness={1}
        sectionColor="#b8b0a0"
        fadeDistance={26}
        infiniteGrid
      />
      <CameraController cameraPreset={cameraPreset} resetCounter={resetCounter} />
    </Canvas>
  );
}
