import "./scene.css";

type Pet = "dragon" | "fox" | "owl" | "turtle";

function Dragon({ lessons }: { lessons: number }) {
  const stage = lessons >= 25 ? 3 : lessons >= 10 ? 2 : lessons >= 3 ? 1 : 0;
  if (stage === 0) {
    return (
      <>
        <path fill="#d58c4d" d="M17 51c-6 2-12-2-11-8 3 3 7 3 12 0l11 1z" />
        <path fill="#e69f52" d="M13 29c1-10 14-17 26-11l4 4 7 4 1 7c-3 6-10 6-17 6l-9 7-11-7z" />
        <path fill="#ffe59e" d="m25 19 2-10 6 8m5 3 6-6 1 9" />
        <path fill="#fff0bc" d="M10 40c8 2 11-2 17 1l3 4 4-2 5 5 5-2c-1 13-7 19-17 19-9 0-17-10-17-25z" />
        <path fill="none" stroke="#d6af7c" d="m15 50 6 5-2 6m17-10 2 5-4 5" />
        <path fill="#f3cf95" stroke="none" d="M22 58q7 1 12-4l-3 8-7 1z" />
        <path fill="#a5bb8c" stroke="none" d="M6 57 2 52l5 2m39 5 5-6 4 1-4 5" />
        <DragonFace />
      </>
    );
  }
  return (
    <>
      {stage >= 2 && (
        <path fill="#ca704b" d="M18 45Q6 40 4 19l11 7 5-12q7 8 9 23z" />
      )}
      {stage === 3 && (
        <path fill="#c17d54" d="M27 43Q38 28 51 18l-3 9 14-9-5 12 6 2Q49 36 42 46Z" />
      )}
      <path fill="#d18c51" d="M31 49c-6 4-13 9-21 5-5-3-7-8-4-12l-4 2 1-8 6 3 1 5c0 4 7 4 12 0z" />
      <path fill="#eaa557" d="M19 48c-1-8 4-18 15-21l14 3-2 12c-1 6-7 11-15 12-7 1-13-1-12-6z" />
      <path fill="#ffdb83" stroke="none" d="M33 53c7-4 9-11 8-18l5 2c1 9-6 16-13 16z" />
      <path fill="#e9a458" d="M29 47c2 5 0 7-2 9l8 1c2 2 0 4-4 4H20c-4-1-3-3-1-6l3-8m19-2v8l6 1c2 2 0 4-3 4h-8l-1-4" />
      <path fill={stage >= 2 ? "#cb6e4a" : "#df8551"} d={stage >= 2
        ? "M26 44C10 38 7 21 9 4l10 10 5-8 5 15 9-6q1 18-12 29z"
        : "M27 44c-9-3-14-10-13-18l9 5 5-6c2 5 3 6 6 8z"} />
      {stage >= 2 && (
        <path stroke="#f8ae68" fill="none" d="M26 41 13 12m14 26L25 14m3 24 7-17" />
      )}
      <path fill="#edac62" d="M26 29c-2-8 2-15 10-17 4-1 9 0 13 4l4 6 7 3v6c-4 5-13 7-23 4" />
      <path fill="#ffe39b" d="m31 15 1-10 7 7m4 0 4-8 3 13" />
      {stage === 3 && (
        <g fill="#fff0a7" stroke="#a26738">
          <path d="m32 5 2-4 2 4-2 4zm14 3 2-4 2 3-2 4z" />
          <path stroke="none" d="M51 5q0 5 5 5-5 0-5 5 0-5-5-5 5 0 5-5zm9 10q0 3 3 3-3 0-3 3 0-3-3-3 3 0 3-3z" />
          <path fill="none" stroke="#ffe199" d="m19 20 2 4m-2 13 3 3m18 4 3-2m-30 6 3 2" />
          <path fill="#f3c574" d="m7 39-2-8 7 4-2 7z" />
        </g>
      )}
      <DragonFace grown />
    </>
  );
}

function DragonFace({ grown = false }: { grown?: boolean }) {
  return (
    <g transform={grown ? "translate(7 -2)" : undefined}>
      <path fill="#664337" stroke="none" d="M30 27a2.1 3.2 0 1 0 4.2 0 2.1 3.2 0 0 0-4.2 0Z" />
      <circle cx="31.6" cy="25.6" r=".7" fill="#fff6d8" stroke="none" />
      <path fill="#bb673e" stroke="none" d="M27 31q3-1 5 0l-2 2q-3 0-3-2" />
      <path fill="none" d="M41 32q3 1 7-1m-4-4 .4.3" />
    </g>
  );
}

function Fox() {
  return (
    <>
      <path fill="#d97d41" d="M39 54c5-14 11-25 21-24-2 5 1 13-4 20-4 6-12 8-19 8z" />
      <path fill="#fff1d2" d="M50 34q5-5 10-4l-1 13-5-2-1-5z" />
      <path fill="#dd8248" d="M25 35q17-6 20 13l-2 9H33l-4-5-5 5H13c-4-3 1-7 5-8z" />
      <path fill="#c56b3d" stroke="none" d="M37 46q7 3 6 11H33l-4-5z" />
      <path fill="#e58e4e" d="m10 30-3-16 13 7 9-1 9-8-1 17 3 7-14 12-15-9-6-5z" />
      <path fill="#fff0cd" stroke="none" d="m8 34 8-4 8 11 8-10 6 4-13 12zM12 19l6 5-5 3zm22-1v9l-5-3z" />
      <path fill="none" d="m15 32 4 1m11 0 4-2" />
      <path fill="#65443a" stroke="none" d="m22 39 5 1-2 3z" />
      <path stroke="#f9aa66" d="m45 51 3-2m-35-9 3 2" />
    </>
  );
}

function Owl() {
  return (
    <>
      <path fill="#ae794d" d="M14 28 11 15l13 6 16-1 12-7-3 17q8 14-1 23-5 7-17 7-13 0-19-9-6-10 2-23z" />
      <path fill="#85593c" d="M13 35c-7 2-8 13-1 20l5 3 3-7zm35 0c7 2 8 13 1 20l-5 3-3-7z" />
      <path fill="#eac99b" stroke="none" d="M18 43q12-9 25 0c1 13-7 16-12 16q-12-1-13-16" />
      <path fill="#f7e0b0" stroke="none" d="M31 29c5-10 15-7 17 1 2 10-9 15-17 8-8 7-19 3-18-6 0-10 12-14 18-3z" />
      <circle cx="23" cy="32" r="3.3" fill="#634332" stroke="none" />
      <circle cx="39" cy="32" r="3.3" fill="#634332" stroke="none" />
      <path fill="#ffefbc" stroke="none" d="M22 30h1v2h-1zm16 0h1v2h-1z" />
      <path fill="#efb356" d="m28 37 3 5 3-5-3-2zm-6 22 5-1 1 3h-6zm14-1 5 1v2h-6z" />
      <path fill="none" stroke="#b48b60" d="m22 47 2 2 2-2m4 0 2 2 2-2m4 0 2 2 2-2m-16 4 2 2 2-2m4 0 2 2 2-2" />
    </>
  );
}

function Turtle() {
  return (
    <>
      <path fill="#99ad78" d="M16 49c-7 3-10 0-12-3l1 7 10 1m0-4-3 9 9 1 4-9m9-1 3 9 9 1-3-11" />
      <path fill="#aebb85" d="M39 44c4-5 4-14 11-15 9-2 13 7 11 12-2 6-8 8-14 8l-6 2z" />
      <path fill="#79915e" d="M10 49c0-12 9-22 20-21 10 0 15 8 17 21-8 5-30 5-37 0z" />
      <path fill="#a6ad69" d="m24 30 9 1 6 10-7 5-11-1-3-7z" />
      <path fill="#c0bc79" d="M10 49c6-1 22 4 37-1l-1 4c-9 6-32 5-37 0z" />
      <path stroke="#546641" fill="none" d="m21 45-4 5m15-4 4 5m3-10 7 4m-28-7-6 5m39-1 4 1 3-2" />
      <circle cx="53" cy="36" r="2" fill="#4a4833" stroke="none" />
      <circle cx="52.5" cy="35.5" r=".65" fill="#fff1c0" stroke="none" />
      <path stroke="#82a298" opacity=".8" fill="none" d="M5 61h5m8 2h13m19-2h10" />
    </>
  );
}

const animals = { fox: Fox, owl: Owl, turtle: Turtle };

export function PetArt({ pet, lessons }: { pet: Pet; lessons: number }) {
  const Animal = pet === "dragon" ? null : animals[pet];
  return (
    <svg className="kingdom-pet-art" viewBox="0 0 64 66" aria-hidden="true" focusable="false"
      stroke="#725440" strokeWidth="1.15" strokeLinecap="round" strokeLinejoin="round">
      <ellipse cx="32" cy="61" rx="22" ry="3.5" fill="#42553a" opacity=".22" stroke="none" />
      {Animal ? <Animal /> : <Dragon lessons={lessons} />}
    </svg>
  );
}
