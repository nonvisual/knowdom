import type { Item } from "../../api/kingdom";
import { Grounds, UnbuiltSite } from "./Grounds";

const roof = "var(--kingdom-roof, #ae773a)";
const roofShade = "var(--kingdom-roof-shade, #734d38)";
const roofLight = "var(--kingdom-roof-light, #e0b766)";
const cloth = "var(--kingdom-cloth, #e4a948)";

function Foundation({ width = 60 }: { width?: number }) {
  return (
    <g stroke="none">
      <ellipse cx="82" cy="122" rx={width} ry="11" fill="#43543c" opacity=".23" />
      <ellipse cx="82" cy="122" rx={width * .84} ry="7" fill="#3c4636" opacity=".22" />
      <path d="m27 126 5-2 5 1-3 2zm94-2 7-2 4 2-5 2zm-66 6 6-1 6 1-3 1z" fill="#e1cf9d" opacity=".8" />
    </g>
  );
}

function Window({ x, y, bright = false }: { x: number; y: number; bright?: boolean }) {
  return (
    <g transform={`translate(${x} ${y})`}>
      <path d="M-5 13V5a5 5 0 0 1 10 0v8Z" fill="#be9b66" stroke="#f4dca8" />
      <path d="M-3.5 11V5a3.5 3.5 0 1 1 7 0v6Z" fill={bright ? "#f8ca75" : "#4b5a56"} />
      <path d="M0 2v9m-3-4h6" fill="none" stroke="#a88651" strokeWidth=".8" />
      <path d="M-6 13H6v2H-6Z" fill="#ccac77" stroke="none" />
    </g>
  );
}

function Pennant({ x, y, small = false }: { x: number; y: number; small?: boolean }) {
  return (
    <g transform={`translate(${x} ${y})${small ? " scale(.72)" : ""}`}>
      <path d="M0 18V0" fill="none" stroke="#9e743e" />
      <path d="M1 2c8-4 14 3 26 0l-7 6 5 4c-9 2-15-5-24-1Z" fill={cloth} />
      <path d="M3 4c7-2 15 3 20 1M3 9c5-1 13 3 17 2" fill="none" stroke="#ffe0a0" opacity=".8" />
      <circle r="1.7" fill="#ffe1a0" stroke="#9e743e" />
    </g>
  );
}

function StoneTurret({ x, y, size = 1 }: { x: number; y: number; size?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path d="m-13 0 14-7 12 7-1 54-13 7-12-5Z" fill="#dfc796" />
      <path d="M-1 4 13 0l-1 54-13 7Z" fill="#b79973" />
      <path d="m-16 0 0-5 15 5 17-6v5L-1 7Z" fill="#e9d39f" />
      <path d="M-17-4Q-4-16 0-38 7-16 16-6L-1 0Z" fill={roof} />
      <path d="M0-36Q5-15 16-6L-1 0Q4-17 0-36Z" fill={roofShade} stroke="none" />
      <path d="m-14-6 13 4 15-5M-10-12l10 3 10-4m-16-5 6 2 7-3m-10-6 3 1 4-2" fill="none" stroke={roofLight} opacity=".82" strokeWidth=".9" />
      <path d="M-11 38h7m-6 4h4m-1 8h5m5-25 7-3m-6 16 6-3m-7 12 5-3" fill="none" stroke="#93795d" opacity=".55" />
      <path transform="skewY(17)" d="M-10 27v-8q2-6 5 0v8Z" fill="#5c5b50" stroke="#f3d9a5" />
      <path transform="skewY(-26)" d="M3 30v-9q3-6 6 0v9Z" fill="#6c6460" stroke="#d4b989" />
      <circle cy="-38" r="2" fill="#f3cd78" />
    </g>
  );
}

function Castle() {
  return (
    <>
      <Foundation width={73} />
      <path d="m13 114 44-18 83 11 8 10-59 13-65-5Z" fill="#9ba078" stroke="#7b8063" />
      <path d="m37 110 4-45 47-17 46 12 1 51-51 14Z" fill="#dfc79b" />
      <path d="m84 66 50-6 1 51-51 14Z" fill="#b3926f" />
      <StoneTurret x={118} y={53} size={.91} />
      <path d="M56 47 88 34l22 10v63l-31 13-23-8Z" fill="#ead4a6" />
      <path d="m79 53 31-9v63l-31 13Z" fill="#b59a79" />
      <path d="m51 49 1-6 20-30 20-8 22 37-3 6-31 12Z" fill={roofShade} />
      <path d="m51 49 21-36 17 17-9 30Z" fill={roofLight} />
      <path d="m72 13 20-8 22 37-34 18 9-30Z" fill={roof} />
      <path d="m55 44 24 11 31-16M60 37l21 11 26-15m-4-6L83 38 64 30m5-8 14 10 16-11m-21-9 16-4" fill="none" stroke={roofLight} strokeWidth=".9" />
      <path d="m50 50 30 12 35-17" fill="none" stroke="#f2cf80" strokeWidth="2" />
      <path d="m66 57 7 3v18l-3 4-4-7zm26-1 7-3v20l-4 6-3-5Z" fill={cloth} stroke="#efd495" />
      <path d="m61 84 9 3m-5 6 7 2m12-8 11-5m1 19 9-5m-8 10 7-3" stroke="#a18567" fill="none" opacity=".7" />
      <Window x={63} y={88} />
      <path d="m44 115 2-26 10 3v6l10 3v-6l10 3v6l10 3v-6l9-2 1 24-19 6Z" fill="#d0b386" />
      <path d="m77 109 19-10v24l-19 6Z" fill="#b28b65" />
      <path d="M60 124v-13q5-10 11 1v15Z" fill="#7b553e" stroke="#f4d5a0" />
      <path d="m66 111 1 13m-4-4 6 2" fill="none" stroke="#b48b64" />
      <StoneTurret x={40} y={72} size={.85} />
      <StoneTurret x={120} y={78} size={.78} />
      <path d="m37 120 6 1v4l-6-3m93-16 9-3v5l-9 3" fill={cloth} stroke="#e8c68a" />
      <Pennant x={91} y={2} small />
      <Pennant x={120} y={44} small />
      <path d="M25 121q-8-10 3-10l4 4 5-1v6zM134 118q2-11 8-8l3 5 7 2-2 4z" fill="#718355" stroke="#63714b" />
    </>
  );
}

function Tower() {
  return (
    <>
      <Foundation width={39} />
      <path d="m49 120 32-13 38 7-1 8-36 8Z" fill="#bdad85" />
      <path d="m60 114 1-58 20-10 19 11 3 58-19 11Z" fill="#e6cfa1" />
      <path d="m83 62 17-5 3 58-19 11Z" fill="#ac9071" />
      <path d="m54 58 1-12 9 3v6l7 3v-6l11 4 4-2v-6l9-3 1 6 7-4v-6l6-3 1 12-3 10-23 13Z" fill="#dac395" />
      <path d="m84 62 25-13-2 11-23 13Z" fill="#bd9b73" />
      <path d="m61 47 2-15 18-21 17 20 2 14-19 10Z" fill={roof} />
      <path d="m82 12 16 19 2 14-19 10 6-21Z" fill={roofShade} />
      <path d="m61 46 20 9 17-10M64 37l18 11 15-9m-30-8 16 10 11-6m-20-11 10 9 7-4" stroke={roofLight} fill="none" />
      <path d="M65 83v-8a4.5 4.5 0 0 1 9 2v10Z" fill="#535c52" stroke="#f3d9a5" />
      <path d="m87 77 9-5 1 23-5 6-4-2Z" fill={cloth} stroke="#ead19a" />
      <path d="m69 91 5 2m-11 2 6 3m26 5 5-2m-12 11 11-6" fill="none" stroke="#a18b68" />
      <path d="M71 119v-12q4-8 9 3v13Z" fill="#826249" stroke="#f8e0b0" />
      <path d="m67 121 13 5 8-3v3l-8 4-14-5Z" fill="#d8ba87" />
      <Pennant x={81} y={2} />
    </>
  );
}

function CottageShell({ pale = "#ebd3a5", dark = "#bc9370" }: { pale?: string; dark?: string }) {
  return (
    <>
      <path d="m41 83 28-29 31 25v40l-30 10-29-12Z" fill={pale} />
      <path d="m70 91 30-12 22-12v42l-52 20Z" fill={dark} />
      <path d="m36 85 30-38 25-11 39 34-32 19-27 6Z" fill={roofShade} />
      <path d="m36 85 30-38 31 36-26 12Z" fill={roofLight} />
      <path d="m66 47 25-11 39 34-33 13Z" fill={roof} />
      <path d="m42 78 30 11 30-12 22-11m-76 6 28 11 20-9 21-13m-63 3 26 12 14-7 16-13m-50 1 24 12 19-12m-32-14 14 11 15-4" fill="none" stroke={roofLight} opacity=".87" />
      <path d="m37 85 34 10 29-8 30-17" fill="none" stroke="#edcc88" strokeWidth="2" />
      <path d="m45 89 1 28m19-23 2 33m8-31 1 29m38-49 1 34m-39 1 38-15m-68 5 19 7" fill="none" stroke="#926b50" strokeWidth="2" opacity=".84" />
      <path d="m85 85 1-9 12-5v10" fill="#edc994" stroke="#cda877" />
      <path d="m89 78 6-3v5" fill="#76614d" />
    </>
  );
}

function Treehouse() {
  return (
    <>
      <Foundation width={56} />
      <path d="M77 122 73 90 55 74l4-7 16 10 5-37 12 2-2 33 19-15 6 5-23 25 2 29 18 6-18 3-21-3-16 3Z" fill="#86644a" stroke="#694e3e" />
      <path d="M82 122c5-17-4-18 1-39l5-23m4 27 16-16m-34 15L62 76" fill="none" stroke="#c19864" />
      <path d="M34 78c-9 4-26-3-23-15-6-10 2-19 10-19-2-10 9-18 20-14 7-11 21-9 28 2 11-2 23 5 21 18 15 5 15 21 6 29l-40 7Z" fill="#637b50" stroke="#667252" />
      <path d="M14 56q2-10 15-9-5-15 14-13 16-17 27 6 18-5 18 10l-17 15-35 5-15-5Z" fill="#91a669" stroke="none" />
      <path d="M25 52q6-10 17-8 5-10 14-8m-37 22 8 3m18-12 8-5m13 5 5 2M29 70l9 1" stroke="#bec984" fill="none" />
      <path d="m42 76 43-16 42 17-2 8-42 15-42-17Z" fill="#c49159" />
      <path d="m43 82 40 14 43-17m-73 4 42-16m-34 18 43-15m-33 18 40-15m-28 19 38-17" stroke="#efc981" fill="none" />
      <g transform="translate(24 4) scale(.7 .66)">
        <CottageShell />
        <Window x={55} y={92} bright />
        <path d="M86 120v-17q6-12 12-8v21Z" fill="#674c3d" stroke="#e6bf89" />
      </g>
      <path d="M45 80v-9m10 12V73m11 13V77m12 13v-9m-34-7 35 13m25-3 20-8m-18 5v-8m16 2v-9m-46 57 11-33m-9 34 11-34m-10 27 3 1m-1-8 3 1m-1-8 4 1m-2-8 3 1" fill="none" stroke="#e9c28a" strokeWidth="1.7" />
      <path d="m115 82 5-3 5 1-1 5-6 2Z" fill={cloth} />
      <path d="M96 30q7-7 11 0-5 0-7 3m21 0q5-5 7-1-4 0-5 4" stroke="#eae4b0" fill="none" opacity=".8" />
    </>
  );
}

function Mill() {
  return (
    <>
      <Foundation width={58} />
      <g transform="translate(-8 19) scale(.9 .82)">
        <CottageShell pale="#efe1b6" dark="#b69773" />
        <Window x={52} y={92} bright />
        <path d="M81 125v-17q4-11 12-9v22Z" fill="#674c3d" stroke="#eed1a1" />
      </g>
      <path d="m89 83 24-30 24 20-5 39-35 14Z" fill="#d9c39b" />
      <path d="m115 89 22-16-5 39-16 7Z" fill="#b29472" />
      <path d="m86 82 26-34 28 24-24 19Z" fill={roofShade} />
      <path d="m86 82 26-34 4 43Z" fill={roof} />
      <path d="m88 80 28 9 21-16M95 71l18 9 17-13m-28-4 10 6 10-8" stroke={roofLight} fill="none" />
      <path d="m100 109 7 2 4-7m16-13 4-3v11l-4 3Z" fill="#725440" stroke="#ebcc91" />
      <g transform="translate(112 75)">
        <g className="kingdom-mill-blades">
          <path d="m-1-29 2 58m-30-27 59-4" stroke="#896443" strokeWidth="2.7" />
          {[0, 90, 180, 270].map((angle) => (
            <g key={angle} transform={`rotate(${angle})`}>
              <path d="m2-6 7-22-9-4-1 24Z" fill="#f6e5bb" stroke="#a68057" />
              <path d="m1-24 7 2m-8 4 6 2m-6 3 4 1m-1-17-4 20" fill="none" stroke="#ceb083" strokeWidth=".7" />
            </g>
          ))}
          <circle r="4.3" fill="#b68353" stroke="#88603e" />
          <circle r="1.6" fill="#f7d794" stroke="none" />
        </g>
      </g>
      <path d="M32 120q5-11 10-2m48-2q3-8 8-1m27 6q6-14 12-5" fill="none" stroke="#79884e" strokeWidth="3" />
    </>
  );
}

function Sanctuary() {
  return (
    <>
      <Foundation width={60} />
      <path d="m26 119 56-23 56 13-2 10-49 13-59-7Z" fill="#c1b397" stroke="#9b9177" />
      <path d="m36 113 46-23 43 14-2 11-39 11Z" fill="#e0ca9e" />
      <path d="m53 99-2-21 13-31 19-16 22 15 15 32-1 23-36 14Z" fill="#e8d6ad" />
      <path d="m83 80 37-2-1 23-36 14Z" fill="#b89c7c" />
      <path d="M43 81C48 58 65 43 83 32c17 10 35 25 42 45l-41 16Z" fill={roof} />
      <path d="M83 32c14 10 35 25 42 45l-41 16c15-17 15-44-1-61z" fill={roofShade} stroke="none" />
      <path d="M83 32C68 45 63 68 64 85m19-53c6 15 7 35 1 61m-38-16 38 12 38-15M49 68l35 11 33-14M55 58l30 11 26-12m-48-9 22 10 17-8" fill="none" stroke={roofLight} />
      <path d="m43 82 41 13 41-17v4l-41 17-41-13Z" fill="#d8b779" />
      <path d="M83 33V20m-5 4 5-6 5 6-5 6Z" fill="#f2d89b" stroke="#a78250" />
      <path d="m53 106 21 7 32-11v8l-31 11-22-7Z" fill="#cfb188" />
      <path d="M63 112v-14q9-14 18 4v16Z" fill="#655c59" stroke="#fae0aa" />
      <path d="M71 105v6m-3-2 3-4 3 5-3 2Z" fill="#e6bb6f" stroke="#ead097" />
      <path d="m99 99 10-4v8l-10 4Z" fill="#d8a969" stroke="#f1d8a7" />
      <path d="m45 111 3-21 6 2v21Zm38 12 1-26 6-3-1 27Zm32-11 1-27 6-3-1 28Z" fill="#f4deb2" />
      <path d="M35 119q-4-12 4-13l7 11m78-4q2-13 10-7l5 4" fill="#82915d" stroke="#69784a" />
    </>
  );
}

const buildings = { castle: Castle, tower: Tower, treehouse: Treehouse, mill: Mill, sanctuary: Sanctuary };

function isBuilding(item: Item): item is keyof typeof buildings {
  return item in buildings;
}

export function SiteArt({ item, owned }: { item: Item; owned: boolean }) {
  const Building = isBuilding(item) ? buildings[item] : null;
  return (
    <svg className="kingdom-site-art" viewBox="0 0 160 140" aria-hidden="true" focusable="false"
      stroke="#78634d" strokeWidth="1" strokeLinecap="round" strokeLinejoin="round">
      {owned
        ? Building ? <Building /> : <Grounds item={item} />
        : <UnbuiltSite item={item} />}
    </svg>
  );
}
