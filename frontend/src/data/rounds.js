/**
 * Interview flow permissions (mirrors backend/app/core/interview_rounds.py).
 * HR logs a walk-in and allocates the next round to a specific person; that person interviews
 * on the same sheet and sends the candidate to the final HR discussion, allocates one more
 * round, or rejects. HR's final discussion decides Selected or Rejected.
 */
export const ROUNDS_MODULE = 'interviewRounds';

export const ROUND_PERMISSIONS = [
  {
    key: 'view_all',
    step: 'HR',
    title: 'See all candidates',
    description: 'For HR and admin. Without this, a person only sees the candidates allocated to them.',
  },
  {
    key: 'allocate',
    step: 'Flow',
    title: 'Allocate next round',
    description: 'Can choose who takes the next interview round.',
  },
  {
    key: 'take_interview',
    step: 'Rounds',
    title: 'Can take interviews',
    description: 'Appears in the "who takes the next round" list and can fill the round allocated to them.',
  },
  {
    key: 'hr_final',
    step: 'Final',
    title: 'HR final decision',
    description: 'Final discussion on salary, timings and culture. Accepting marks the candidate Selected.',
  },
];

/** A permission block for the rounds module with every action set to `value`. */
export const allRoundPermissions = (value) =>
  Object.fromEntries(ROUND_PERMISSIONS.map((r) => [r.key, value]));

export const DECISION_LABELS = {
  final: 'Sent to final HR discussion',
  next: 'Allocated the next round',
  reject: 'Rejected',
};
