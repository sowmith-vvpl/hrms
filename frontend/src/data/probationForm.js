export const EMPLOYEE_SECTIONS = [
  {
    id: 'A',
    title: 'Work & Responsibilities',
    fields: [
      { key: 'sec_a_key_resp', label: 'What were your key responsibilities during probation?' },
      { key: 'sec_a_comp_proj', label: 'Which projects or assignments did you complete?' },
      { key: 'sec_a_meas_impact', label: 'What measurable impact did your work have?' },
      { key: 'sec_a_skills_imp', label: 'Which skills did you improve?' },
      { key: 'sec_a_challenges', label: 'What challenges did you face, and how did you handle them?' },
    ],
  },
  {
    id: 'B',
    title: 'Learning & Development',
    fields: [
      { key: 'sec_b_tech_learned', label: 'What new technologies, tools, or processes did you learn?' },
      { key: 'sec_b_feedback_applied', label: 'How did you apply feedback from your manager or team?' },
      { key: 'sec_b_top_3_learned', label: 'What are the top 3 things you learned professionally?' },
    ],
  },
  {
    id: 'C',
    title: 'Collaboration & Communication',
    fields: [
      { key: 'sec_c_collaboration', label: 'How did you collaborate with your team?' },
      { key: 'sec_c_comm_rating', label: 'Rate your communication skills (1-10)', type: 'rating10' },
      { key: 'sec_c_initiative', label: 'Did you take initiative beyond assigned tasks? Give examples.' },
    ],
  },
  {
    id: 'D',
    title: 'Future Goals',
    fields: [
      { key: 'sec_d_imp_areas', label: 'What areas do you want to improve further?' },
      { key: 'sec_d_continue_interest', label: 'Interested in continuing with the company?', type: 'interest' },
      { key: 'sec_d_future_roles', label: 'Which future roles or responsibilities interest you?' },
    ],
  },
];

export const MANAGER_SECTIONS = [
  {
    id: 'A',
    title: 'Work review',
    fields: [
      { key: 'mgr_sec_a_key_resp', label: 'Key responsibilities — manager view' },
      { key: 'mgr_sec_a_comp_proj', label: 'Completed work — manager view' },
      { key: 'mgr_sec_a_meas_impact', label: 'Impact — manager view' },
      { key: 'mgr_sec_a_skills_imp', label: 'Skills improved — manager view' },
      { key: 'mgr_sec_a_challenges', label: 'Challenges handled — manager view' },
      { key: 'mgr_sec_a_supervision', label: 'Supervision needed', type: 'supervision' },
    ],
  },
  {
    id: 'B',
    title: 'Learning review',
    fields: [
      { key: 'mgr_sec_b_tech_learned', label: 'Learning — manager view' },
      { key: 'mgr_sec_b_feedback_applied', label: 'Feedback applied — manager view' },
      { key: 'mgr_sec_b_top_3_learned', label: 'Growth — manager view' },
    ],
  },
  {
    id: 'C',
    title: 'Collaboration review',
    fields: [
      { key: 'mgr_sec_c_collaboration', label: 'Collaboration — manager view' },
      { key: 'mgr_sec_c_comm_rating', label: 'Communication rating (1-10)', type: 'rating10' },
      { key: 'mgr_sec_c_initiative', label: 'Initiative — manager view' },
      { key: 'mgr_sec_c_professionalism', label: 'Professionalism' },
      { key: 'mgr_sec_c_feedback', label: 'Response to feedback' },
    ],
  },
  {
    id: 'D',
    title: 'Recommendation',
    fields: [
      { key: 'mgr_sec_d_imp_areas', label: 'Improvement areas — manager view' },
      { key: 'mgr_sec_d_continue_interest', label: 'Continue interest — manager view', type: 'interest' },
      { key: 'mgr_sec_d_future_roles', label: 'Future roles — manager view' },
      { key: 'mgr_sec_d_recommend', label: 'Recommendation' },
      { key: 'mgr_sec_d_conversion', label: 'Conversion / confirmation recommendation' },
      { key: 'mgr_sec_d_comments', label: 'Closing comments' },
    ],
  },
];
