export const APPRAISAL_AREAS = [
  { key: 'job_knowledge', title: 'Job knowledge & Technical Skills', objective: 'Knowledge of products, policies and procedures; OR knowledge of techniques, skills, equipment, procedures, and materials to perform the assigned job.' },
  { key: 'quality', title: 'Quality of work', objective: 'Freedom from errors and mistakes. Accuracy, First time right, quality of work in general.' },
  { key: 'productivity', title: 'Productivity', objective: 'Productivity of the employee: speed at which work is completed, deploying tools for smart work, usage of AI and other tools for productivity gains.' },
  { key: 'planning', title: 'Planning, Organizing, Directing, Controlling & Decision-making', objective: 'Ability to analyse work, set goals, develop plans of action, utilize time. Contribute to a motivating climate, achieve teamwork, measure work in progress, take corrective action. Make decisions and the quality and timeliness of those decisions.' },
  { key: 'reliability', title: 'Reliability, Compliance, Discipline, attendance & Cooperation', objective: 'Trusted to be available, complete work properly and on time. Reliable, trustworthy, persistent. Consistency in coming to work and conforming to scheduled work hours. Willingness to work harmoniously and respond positively to instructions and procedures.' },
  { key: 'initiative', title: 'Initiative, creativity & Process orientation', objective: 'Ability to take new initiatives to improve business, productivity, quality etc. Proceed with a task without being told, develop new processes or SOPs, give constructive suggestions, train and mentor peers and subordinates.' },
  { key: 'self_development', title: 'Self-Development', objective: 'Self-development undertaken during the reporting period, achievements and certifications obtained — especially in new technology, AI agents etc.' },
];

export const RATING_SCALE = [
  { scale: 5, rating: 'OUTSTANDING', description: 'Always exceeded expectations/standards, maintained consistency in delivering qualitative work.' },
  { scale: 4, rating: 'VERY GOOD', description: 'Frequently exceeded standards but always met expectation/standards.' },
  { scale: 3, rating: 'GOOD', description: 'Just met expectations / standards.' },
  { scale: 2, rating: 'NEEDS IMPROVEMENT', description: 'Sometimes met but often missed expectations/standards.' },
  { scale: 1, rating: 'UNSATISFACTORY', description: 'Always missed expectations/standards.' },
];

export const STATUS_LABEL = {
  not_started: 'Not started',
  draft: 'Draft',
  submitted: 'Submitted',
  manager_reviewed: 'Manager reviewed',
  finalized: 'Finalized',
};
