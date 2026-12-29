import type { Item } from "../../api/kingdom";

function Flower({ x, y, color, size = 1 }: { x: number; y: number; color: string; size?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${size})`}>
      <path d="M0 10 1 1m-1 6-4-3m5 1 4-2" stroke="#60794e" fill="none" strokeWidth="1.25" />
      <path d="M1 0c-6 2-7-2-4-4-1-4 3-5 5-2 4-1 6 3 3 5-1 2-3 3-4 1Z" fill={color} stroke="none" />
      <circle cx="1" cy="-2" r="1.25" fill="#ffe6a1" stroke="none" />
    </g>
  );
}

function Soil({ color = "#7a7b51" }: { color?: string }) {
  return <ellipse cx="80" cy="122" rx="57" ry="10.5" fill={color} opacity=".35" stroke="none" />;
}

function Flowers() {
  return (
    <>
      <Soil />
      <path d="M19 122c27-15 58-19 107-12l13 8c0 11-95 14-120 4Z" fill="#8f9a62" stroke="none" />
      <path d="m22 122 9 2 9-3 10 3 12-3 10 3 14-4 12 3 12-4 15 1 12-3" fill="none" stroke="#d3bc8d" strokeWidth="3" />
      <Flower x={40} y={109} color="#f0bb98" />
      <Flower x={52} y={112} color="#e5a564" size={.85} />
      <Flower x={62} y={104} color="#db8e91" size={1.2} />
      <Flower x={73} y={109} color="#f2d394" />
      <Flower x={82} y={101} color="#ecb0a7" size={1.25} />
      <Flower x={96} y={109} color="#ae8bad" />
      <Flower x={112} y={107} color="#f0c475" size={.88} />
      <Flower x={124} y={110} color="#e99991" size={.8} />
      <path d="M79 91q-8-7-6 0l6 1q8-11 8-4l-7 5" fill="#ffe1a0" stroke="#cc9c61" strokeWidth=".6" />
    </>
  );
}

function Banner() {
  return (
    <>
      <Soil />
      <path d="m47 124 30-10 34 8-5 7-25 4-30-4Z" fill="#b9ac86" />
      <path d="m64 124 20-7 17 5-1 5-17 4-19-3Z" fill="#d6be8f" />
      <path d="M78 123 79 54h4l-1 70Z" fill="#8b6445" stroke="#d5aa67" />
      <path d="M80 60c13-6 29 9 53-1l-9 13 10 8c-22 11-38-4-54 1Z" fill="var(--kingdom-cloth, #d9a74b)" />
      <path d="M82 62c15-4 30 9 47 0m-47 16c14-4 28 9 48 1" stroke="#ffe0a6" fill="none" />
      <path d="m99 70 4-4 4 5-4 4Z" fill="#fff1bd" stroke="#96683d" strokeWidth=".6" />
      <circle cx="81" cy="54" r="3" fill="#f3cf86" />
      <path d="M50 119q1-9 5-8l3 5 5-2 1 7m37-3q3-11 8-8l2 5 8-2 3 5" fill="#81905d" stroke="#6b7b55" />
    </>
  );
}

function Bridge() {
  return (
    <>
      <path d="M9 112C46 92 76 94 99 97c14 2 38-1 50-7l5 8-6 14c-23 4-46 6-62 7-21 0-48 5-72 7Z" fill="#465f60" opacity=".27" stroke="none" />
      <path d="m11 108 29-19 13 5 17 7 28 1 24-6 22-10 9 6-30 20-26 8-38-2-24 10-19-4Z" fill="#be9b71" />
      <path d="M16 124v-5l20-13c15-10 33-16 51-15 19 2 34 3 63-4l-1 8c-24 19-33 20-51 24l-14 3c-3-18-32-14-49 6Z" fill="#b89c7a" />
      <path d="m14 117 20-13c22-14 37-18 54-15 16 2 39 1 60-5l3 5c-19 12-38 15-61 15-22-3-42 5-54 15l-19 6Z" fill="#dcc092" />
      <path d="m31 109 9 6m5-13 9 4m5-10 10 5m5-9 7 7m8-8 6 7m10-7 7 7m11-8 6 5M19 122l16 1m69-10 10-2m4-4 5-1m11-7 8-3" fill="none" stroke="#9d7e5d" opacity=".72" />
      <path d="M15 114v-13l18-11 10 3v-8l19-9 8 4 12-2v-5l20 3 5 6 14-3v-6l18-6 9 3v15l-10 4v-9l-17 6v5l-16 4-8-6-15-1v6l-15-1-7-4-16 8v7l-12-3Z" fill="#e1c59a" />
      <path d="m14 102 19-12 10 3 2-8 17-9 8 4 12-2v-5l20 3 5 6 14-3v-6l18-6 9 3" fill="none" stroke="#ffe1ad" strokeWidth="1.8" />
      <path d="M32 126v-11l14-10 3-6 12-6 9 4 15-3 2-5 20 1 7 5 13-5v-6l18-8 9 2v12l-9 5v-8l-17 9v5l-16 6-6-5-17-1-5 6-15 1-9-3-11 6-2 5Z" fill="#c6a378" />
      <path d="m34 115 13-10 2-6 12-6 9 4 15-3 2-5 20 1 7 5 13-5v-6l18-8 9 2" fill="none" stroke="#edcd9c" strokeWidth="1.75" />
      <path d="m38 118 6-4m9-10 6-4m37-7 8 1m29-6 8-4m-73 38 7-2m24 3 10-3" fill="none" stroke="#b28b64" />
    </>
  );
}

function Garden() {
  return (
    <>
      <Soil />
      <path d="m19 113 55-29 66 15 2 13-50 23-68-15Z" fill="#bba176" />
      <path d="m19 111 55-29 64 16-48 26Z" fill="#e3c28d" />
      <path d="m30 111 19-10 24 6-20 11Zm35 9 20-11 29 7-22 11ZM57 97l19-11 26 7-21 11Zm35 10 18-11 22 5-20 12Z" fill="#97704e" stroke="#b58a54" />
      <path d="m33 111 17-8m19 17 17-8m-23-15 15-8m19 18 14-8m-65 17 17-9m18 18 19-10m-26-14 16-9m18 18 14-8" stroke="#cab17a" fill="none" strokeWidth=".8" />
      <path d="M23 110v-13m14 6V89m14 6V82m14 5V74m12 11V71m15 17V75m15 17V79m15 17V82m14 17V86M23 100l54-28 59 16M23 106l54-28 59 16m-112 24 66 15 50-23" stroke="#e9ce9d" strokeWidth="2" fill="none" />
      <path d="m35 109 5 1 5-3 5 1 4-4m19 15 5-2 5-3 5 1 5-2m-30-17h5l5-3 6-2 4-1m18 16 6-1 5-3 6-3" stroke="#8da05a" strokeWidth="3.3" fill="none" />
      <Flower x={43} y={103} color="#e4a178" size={.7} />
      <Flower x={83} y={111} color="#e1a47d" size={.72} />
      <Flower x={121} y={99} color="#f1ca83" size={.7} />
      <path d="M23 115v-4h5l2 7-4 2Zm107-2 1-7h6l2 7-4 3Z" fill="#ad7958" stroke="#e6c690" />
    </>
  );
}

function Nest() {
  return (
    <>
      <Soil color="#666e50" />
      <path d="M53 125c-7-4-6-12 2-17l19-8 19 3 13 15c-10 7-28 11-53 7Z" fill="#a69a81" />
      <path d="m52 124 6-11 18-5 14 2-9 11 25-3-8 7-31 6Z" fill="#887f69" stroke="none" />
      <path d="M39 106q1-13 11-12c6-11 18-16 33-16 15 0 29 6 38 15l7 10-17 9-26 4-32-3Z" fill="#a57c50" />
      <ellipse cx="82" cy="96" rx="36" ry="13" fill="#6c543e" stroke="#d4ab72" strokeWidth="2.5" />
      <path d="M62 99c-7-4-4-17 2-22 6-4 13 8 12 15 0 5-9 9-14 7Zm28 4c-9-1-11-8-8-15 6-14 17-14 19 1 2 9-3 14-11 14Z" fill="#ecce92" stroke="#987953" />
      <path d="m62 87 2-2m6 9 1-2m18 2 2 1m3-8 1 1m1 9 1 0" fill="none" stroke="#b68e64" strokeWidth="1.65" />
      <path d="M41 99c24 15 52 16 84 1M45 95q24 12 65 9m-71 0 38 9 40-4m-63 7 48-5 26-9m-68-21-19 8m70-4 15 8m-82 21 18 1-15 5m58-8 22-3-7 7" fill="none" stroke="#d4ad75" />
      <path d="M40 118q0-9 7-10l4 4 4 2m52 8q6-10 12-6l2 4" fill="#8d985f" stroke="#728057" />
    </>
  );
}

function Pond() {
  return (
    <>
      <path d="M22 116c3-10 27-16 41-15 24 2 27-12 55-6 19 4 29 13 23 24-10 13-59 15-93 13-18-1-31-7-26-16Z" fill="#819464" stroke="none" />
      <path d="M24 115c8-10 33-12 46-13 19 0 34-8 49-5 15 2 23 8 20 16-6 13-40 15-73 15-22 1-48-4-42-13Z" fill="#a3a78a" stroke="#c6bf99" strokeWidth="2" />
      <path d="M30 116c10-8 26-10 42-11 19 0 35-8 48-5 15 3 18 8 13 14-12 11-48 12-69 11-15 0-36-2-34-9Z" fill="#719b99" stroke="#668680" />
      <path d="M36 116q19 1 37-5t47-8m-65 19q27-2 47-7m8 1 14-4" fill="none" stroke="#b8d0b1" opacity=".85" strokeWidth="1.3" />
      <path d="M39 114q-10 2-9-1l4-1-3-1q6-4 10 0Zm68-1q-12 3-13 0l4-2-3-1q8-4 13-1Z" fill="#809d68" stroke="#657d56" />
      <path d="M98 108q-3-5 0-6l3 3 2-4 2 4q0 3-7 3Z" fill="#e7b5af" stroke="none" />
      <path d="M37 110 35 99m2 12 3-13m80 6 3-11m2 13 3-10m3 13 4-7m-87 22-2-6m1 6 5-6" fill="none" stroke="#668455" strokeWidth="1.4" />
      <path d="m27 117 7 2-4 4-9-1zm99-16 7-2 7 2-3 4-9-1zm-13 25 8-5 9 2 0 4-11 2Z" fill="#bfb3a0" stroke="#888878" />
    </>
  );
}

function Market() {
  return (
    <>
      <Soil />
      <path d="m21 119 27-20 56-3 35 16-27 18-50 3Z" fill="#baa57b" stroke="#a59372" />
      <path d="m27 119 37 10 49-3 19-12m-84 6 16 4 11-1m20 1 15-2" fill="none" stroke="#dfc5a0" />
      <path d="m83 104 1-22 24-6 25 12v23l-24 8Z" fill="#9d6d4d" />
      <path d="m86 95 25 10 22-10v7l-24 10-23-11Z" fill="#d6aa73" />
      <path d="m74 87 30-23 19 6 20 22-30 12Z" fill="#d9aa67" />
      <path d="m83 90 29-23 6 2-25 24Zm20 7 18-27 6 6-15 24Zm10 5 19-20 6 5-14 11Z" fill="#f1d49a" stroke="none" />
      <path d="m32 119 1-33 25-12 29 17-2 33-29 7Z" fill="#9a6849" />
      <path d="m59 98 28-7-2 33-29 7Z" fill="#785640" />
      <path d="m35 111 23 8 28-10v5l-28 10-24-9Z" fill="#d8ab73" />
      <path d="m35 96-3 22m24-14 1 26m24-31-1 25" stroke="#e2bd82" strokeWidth="2" fill="none" />
      <path d="m22 96 24-32 31-10 24 31-37 25Z" fill="var(--kingdom-cloth, #d9a74b)" />
      <path d="m30 99 25-35 7-2-22 40Zm20 6 21-46 7-2-16 52Zm17 2 16-44 4 6-10 31Zm16-12 8-21 5 6-2 8Z" fill="#f7e1b4" stroke="none" />
      <path d="M22 96q3 10 11 5 4 8 12 4 5 9 12 4 5 6 11-1 7 1 9-7 7 2 10-8 8 2 14-8Z" fill="var(--kingdom-roof, #aa7043)" stroke="#916948" />
      <path d="m22 96 42 13 37-24m-55-21 31-10" fill="none" stroke="#f8dfa7" strokeWidth="1.6" />
      <path d="m95 116 11-4 10 3-1 10-11 4-10-4Z" fill="#ad7850" />
      <path d="m95 116 10 4 11-5m-11 5-1 9m-8-8 8 4 11-4" fill="none" stroke="#e2ba80" />
      <path d="M99 117q1-5 4-4 2-4 4 0 4-1 5 2l-7 4Z" fill="#c48258" stroke="#e3ba82" />
    </>
  );
}

const grounds = { flowers: Flowers, banner: Banner, bridge: Bridge, garden: Garden, nest: Nest, pond: Pond, market: Market };

function isGrounds(item: Item): item is keyof typeof grounds {
  return item in grounds;
}

export function Grounds({ item }: { item: Item }) {
  if (!isGrounds(item)) return null;
  const Art = grounds[item];
  return <Art />;
}

function Ruin({ castle = false }: { castle?: boolean }) {
  return (
    <g transform={castle ? "translate(-18 -21) scale(1.22 1.18)" : undefined}>
      <path d="m33 124 4-19 26-13 31 5 20-10 10 11 8 21-37 11Z" fill="#a4987b" />
      <path d="M48 113 47 93l10-4-1-15 9-4 8 4 1 12 8 4 7-3 1-7 10-6 7 4 2 11 6 3v18l-17 10-16-3-14 3Z" fill="#afa68b" stroke="#887d63" />
      <path d="m48 94 12 5 14-6 10 4 7-5 7 2 12-7m-53-13 8 2 8-2m16 7 9 3 9-6M80 96v19M60 99v13m34-15v18" fill="none" stroke="#d4c7a6" />
      <path d="m40 120 17-7 12 3-1 7-12 4-16-3zm57 0 14-7 14 4 3 6-16 5-14-3Z" fill="#c2b598" stroke="#948770" />
      <path d="m54 115 1 10m53-10 3 10m-43-42 5 2m25 14 10-4m-24 19 6-2" fill="none" stroke="#877a65" opacity=".7" />
      <path d="m36 120 5-7 4 2 6-1 4 4m53-5 7-9 7 3 4 7 7 2m-70 8 8-5 6 2 9-2 7 5" fill="#879067" stroke="#788461" />
    </g>
  );
}

function PlotHint({ item }: { item: keyof typeof grounds }) {
  switch (item) {
    case "bridge":
      return <path d="m45 119 9-5 9 2 1 4-10 4Zm22-7 11-5 11 2v4l-11 4Zm26-6 10-5 11 2-1 5-12 3Z" fill="#c6bda4" />;
    case "pond":
      return <path d="M47 120q7-8 27-7t28-4q12-1 14 4 2 7-25 11-32 5-44-4Z" fill="#a0a98a" stroke="#bab59b" />;
    case "garden":
      return <path d="M47 113v-10m16 6V98m17 6V94m14 12V96m13 13v-9m-60 6 33-10 27 7m-59 8 32-10 27 7" fill="none" stroke="#c7b698" strokeWidth="1.6" />;
    case "nest":
      return <path d="m63 117 20-8m-21 2 35 6m-20 1 21-12m-5 4 13 3" fill="none" stroke="#baaa87" strokeWidth="1.4" />;
    case "banner":
      return <path d="M78 120v-20l4 4 2-2v18l-3 2Z" fill="#bba882" />;
    case "market":
      return <path d="m60 108 11-5 13 4-1 10-11 6-12-5Zm0 0 12 4 12-5m-12 5v10" fill="#b4a07d" />;
    case "flowers":
      return <path d="m55 116 6-3 4 2 7-3m7 4 7-3 5 1 5-4m-23 13 5-2 5 2 7-2" fill="none" stroke="#d7c6a9" strokeWidth="1.7" />;
  }
}

export function UnbuiltSite({ item }: { item: Item }) {
  return (
    <g opacity={item === "castle" ? ".83" : ".72"}>
      <Soil />
      {isGrounds(item)
        ? <>
            <path d="M24 119q13-16 48-16 37-7 60 8l5 7q-20 12-58 12-45 0-55-11Z" fill="#9d9a74" stroke="#a6a17f" />
            <path d="m30 118 11-4 7 3-1 6-12 2Zm29 7 12-4 7 2 2 4-12 3Zm52-12 10-6 8 3 4 7-13 3Z" fill="#beb399" stroke="#968c74" />
            <path d="M51 114q3-8 7-6l4 5m40 7q3-9 6-6l4 4m-32-7 3-2 8 1m-1 14 7 1" fill="none" stroke="#71815b" strokeWidth="1.6" />
            <PlotHint item={item} />
          </>
        : <Ruin castle={item === "castle"} />}
    </g>
  );
}
