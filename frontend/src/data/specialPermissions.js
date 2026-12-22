/**
 * Permissions that are not plain view/create/edit/delete (mirrors backend/app/core/special_permissions.py).
 * They sit in the same role matrix, each under its own module key, and are switched on and off
 * from Roles & Permissions.
 */
import { ROUNDS_MODULE, ROUND_PERMISSIONS } from './rounds';

export const EMPLOYEE_DIRECTORY_MODULE = 'employeeDirectory';
export const BUSINESS_UNIT_MODULE = 'businessUnit';
export const ANNUAL_APPRAISAL_MODULE = 'annualAppraisal';
export const PROBATION_MODULE = 'probation';

export const BUSINESS_UNIT_PERMISSIONS = [
  {
    key: 'operations',
    step: 'Ops',
    title: 'Operations universe',
    description:
      'See Operations hiring, directory, reports, assets and dashboard data. Turn on only Tech (not this) to lock the role to Tech.',
  },
  {
    key: 'tech',
    step: 'Tech',
    title: 'Tech universe',
    description:
      'See Tech hiring, directory, reports, assets and dashboard data. Grant both Operations and Tech for a switcher (typical Super Admin).',
  },
];

export const EMPLOYEE_DIRECTORY_PERMISSIONS = [
  {
    key: 'view_ctc',
    step: 'Salary',
    title: 'See and change salary (CTC)',
    description:
      'Shows each employee\'s current CTC in the Employee Directory and lets this role set it. Without it the salary is never sent to this role\'s browser.',
  },
  {
    key: 'generate_letters',
    step: 'Letters',
    title: 'Generate letters',
    description:
      'Prepare and print internship and other letters as PDFs, and open letters already issued. A letter carries the salary, so give this only to people who may see salary details.',
  },
  {
    key: 'manage_exit',
    step: 'Resignation',
    title: 'Record resignations & notice period',
    description:
      'Record that someone has resigned, set their last working day, withdraw a resignation, and reopen a finished exit interview for correction.',
  },
  {
    key: 'exit_interview',
    step: 'Exit interview',
    title: 'Run exit interviews',
    description:
      'Start the exit interview on the last working day, hand the screen to the person leaving, add HR\'s part with their own password, and print the signed form. The answers are private to this permission.',
  },
];

export const ANNUAL_APPRAISAL_PERMISSIONS = [
  {
    key: 'view',
    step: 'Open',
    title: 'Open Annual Appraisal',
    description: 'Shows Annual Appraisal in the sidebar. Without this the module stays hidden.',
  },
  {
    key: 'fill',
    step: 'Fill',
    title: 'Fill own annual appraisal',
    description: 'Lets this role save and submit their own yearly appraisal while the window is open.',
  },
  {
    key: 'review',
    step: 'Review',
    title: 'Review reportees',
    description: 'Lets a manager rate and comment on people who report to them, and release feedback to those people.',
  },
  {
    key: 'manage',
    step: 'Manage',
    title: 'HR / management command center',
    description: 'See every employee in the universe, set the appraisal window, finalize management ratings, and release all feedback.',
  },
];

export const PROBATION_PERMISSIONS = [
  {
    key: 'view',
    step: 'Open',
    title: 'Open Probation & Onboarding',
    description: 'Shows Probation & Onboarding in the sidebar. Without this the module stays hidden.',
  },
  {
    key: 'fill',
    step: 'Fill',
    title: 'Fill own probation form',
    description: 'Lets this role save and submit their own probation self-appraisal.',
  },
  {
    key: 'review',
    step: 'Review',
    title: 'Review probation forms',
    description: 'Lets a manager complete the probation review for people who report to them.',
  },
  {
    key: 'manage',
    step: 'Manage',
    title: 'HR probation register',
    description: 'Onboard employees and interns from the directory, edit probation dates, and see the HR dashboard.',
  },
];

export const SPECIAL_MODULES = {
  [ROUNDS_MODULE]: {
    title: 'Interview Rounds',
    description:
      'How this role works on the shared evaluation sheet. HR uses Recruitment & Walk-Ins; interviewers only need Interview Evaluation (view) plus "Can take interviews" and see just the candidates handed to them.',
    permissions: ROUND_PERMISSIONS,
  },
  [EMPLOYEE_DIRECTORY_MODULE]: {
    title: 'Employee Directory — Salary, Letters & Exit',
    description: 'Who may see and change an employee\'s current CTC, generate letters, record resignations and run exit interviews. Everything else in the directory follows the Employee Directory row above.',
    permissions: EMPLOYEE_DIRECTORY_PERMISSIONS,
  },
  [BUSINESS_UNIT_MODULE]: {
    title: 'Business Unit — Operations / Tech',
    description:
      'Which universe this role may enter. One toggle locks them to that side; both toggles show an Ops | Tech switcher in the header. Data never crosses universes.',
    permissions: BUSINESS_UNIT_PERMISSIONS,
  },
  [ANNUAL_APPRAISAL_MODULE]: {
    title: 'Annual Appraisal',
    description: 'Yearly performance appraisal. People use the existing HRMS login; access is only these toggles.',
    permissions: ANNUAL_APPRAISAL_PERMISSIONS,
  },
  [PROBATION_MODULE]: {
    title: 'Probation & Onboarding',
    description: 'Probation register and probation self / manager forms. People already in Employee Directory are linked here — no separate login.',
    permissions: PROBATION_PERMISSIONS,
  },
};

export const isSpecialModule = (module) => Object.prototype.hasOwnProperty.call(SPECIAL_MODULES, module);

/** A permission block for a special module with every action set to `value`. */
export const specialBlock = (module, value) =>
  Object.fromEntries(SPECIAL_MODULES[module].permissions.map((p) => [p.key, value]));
