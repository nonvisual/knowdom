import type { KidPracticeHome, StartSelection } from "../../api/firstMission";
import type { SideMissionOptions, SideMissionSelection } from "./SideMissionChooser";

export function sideOptions({ side }: KidPracticeHome): SideMissionOptions {
  return {
    mix: side.generated_modes.includes("mixed"),
    familiar: side.generated_modes.includes("familiar"),
    practiseAgain: side.generated_modes.includes("retry"),
    // Both worksheet plans keep the existing twelve-question estimate.
    worksheets: side.worksheet_mission_types.map((kind) => ({ kind, minutes: 10 })),
    defaultMinutes: side.default_minutes,
    lengths: side.lengths.map(({ minutes, base_coins }) => ({ minutes, baseCoins: base_coins })),
  };
}

export function hasSideChoice(options: SideMissionOptions) {
  return options.mix || options.familiar || options.practiseAgain || options.worksheets.length > 0;
}

export function allowedSide(selection: SideMissionSelection, options: SideMissionOptions): StartSelection | undefined {
  switch (selection.kind) {
    case "mix":
      return options.mix ? { mode: "mixed", minutes: selection.minutes } : undefined;
    case "familiar":
      return options.familiar ? { mode: "familiar", minutes: selection.minutes } : undefined;
    case "again":
      return options.practiseAgain ? { mode: "retry", minutes: selection.minutes } : undefined;
    default:
      return options.worksheets.some(({ kind }) => kind === selection.kind)
        ? { mode: "worksheet", mission_type: selection.kind } : undefined;
  }
}
