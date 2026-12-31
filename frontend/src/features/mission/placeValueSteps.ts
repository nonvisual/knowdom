type MentalOperation = "addition" | "subtraction";
type Equation = [left: number, right: number, answer: number];

function chunks(amount: number) {
  return [1000, 100, 10, 1]
    .map((place) => ({ place, value: Math.floor(amount / place) % 10 * place }))
    .filter(({ value }) => value > 0);
}

export function placeValueSteps([left, right, answer]: Equation, operation: MentalOperation) {
  const direction = operation === "addition" ? 1 : -1;
  const parts = chunks(right);
  let running = left;
  function move(amount: number): Equation {
    const before = running;
    running += direction * amount;
    return [before, amount, running];
  }

  const groups = parts.map(({ place, value }) => {
    // Break only at a larger place than the chunk (e.g. split tens at a hundred).
    // Reaching a boundary exactly is already one move, and a zero move adds nothing.
    for (const boundary of [100, 10]) {
      const remainder = running % boundary;
      const distance = direction === 1 ? boundary - remainder : remainder;
      if (boundary > place && remainder !== 0 && distance < value) {
        const amounts = [distance, ...chunks(value - distance).map(({ value: part }) => part)];
        return { bridge: { whole: value, amounts, target: running + direction * distance },
          moves: amounts.map(move) };
      }
    }
    return { bridge: null, moves: [move(value)] };
  });
  return running === answer ? { parts: parts.map(({ value }) => value), groups } : null;
}
