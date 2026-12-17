import type { Ref } from "react";

export function SingleChoice<T extends string>({ choices, labels, label, onChoose, attach }: {
  choices: readonly T[];
  labels: Record<T, string>;
  label: string;
  onChoose: (choice: T) => void;
  attach: Ref<HTMLDivElement>;
}) {
  return <div className="single-choice" role="group" aria-label={label} ref={attach}>
    {choices.map((choice) => <button key={choice} type="button" className="kd-button"
      aria-label={labels[choice]} onClick={() => onChoose(choice)}>{choice}</button>)}
  </div>;
}
