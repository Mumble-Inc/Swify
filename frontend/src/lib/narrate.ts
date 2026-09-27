let lastSpokenStepId: string | null = null;

export function narrateInstruction(stepId: string, instruction: string): void {
  if (typeof window === "undefined" || !window.speechSynthesis) {
    return;
  }
  if (lastSpokenStepId === stepId) {
    return;
  }
  lastSpokenStepId = stepId;

  window.speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(instruction);
  utterance.rate = 1;
  window.speechSynthesis.speak(utterance);
}

export function resetNarration(): void {
  lastSpokenStepId = null;
  window.speechSynthesis?.cancel();
}
