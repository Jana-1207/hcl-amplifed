/**
 * TypeScript mirrors of the FastAPI response contracts in `backend/app/schemas.py`.
 * Keep these in sync when the API changes.
 */

export type AiSource = "llm" | "deterministic";
export type SkillStatus = "mastered" | "on_track" | "weak" | "missing";
export type ActivityStatus = "not_started" | "in_progress" | "completed";
export type PhaseStatus = "completed" | "current" | "upcoming";

export interface AiStatus {
  enabled: boolean;
  provider: string | null;
  provider_label: string | null;
  model: string | null;
  mode: AiSource;
  /** True/false once a live round-trip has been attempted, null before that. */
  verified: boolean | null;
  /** True while the circuit breaker is holding calls back after failures. */
  paused: boolean;
  error: string | null;
}

export interface User {
  id: string;
  username: string;
  display_name: string;
  created_at: string;
  last_login_at: string | null;
}

export interface AuthResult {
  token: string;
  expires_at: string;
  user: User;
  /** An existing profile for this account, so returning users skip onboarding. */
  learner_id: string | null;
}

export interface SessionInfo {
  user: User;
  learner_id: string | null;
}

export interface Role {
  id: string;
  title: string;
  description: string;
}

export interface Meta {
  app_name: string;
  version: string;
  ai: AiStatus;
  catalog: Record<string, number>;
  roles: Role[];
}

export interface Learner {
  id: string;
  name: string;
  goal_text: string;
  goal_summary: string;
  target_role_id: string | null;
  target_role_title: string;
  experience_level: string;
  weekly_hours: number;
  target_weeks: number;
  interests: string[];
  preferences: Record<string, unknown>;
  profile_source: string;
  created_at: string;
  is_demo: boolean;
}

export interface LearnerSummary {
  id: string;
  name: string;
  goal_title: string;
  created_at: string | null;
  is_demo: boolean;
}

export interface DraftSkill {
  skill_id: string;
  name: string;
  proficiency: number;
  stated: boolean;
}

export interface DraftProfile {
  name: string;
  goal_summary: string;
  target_role_id: string | null;
  target_role_title: string;
  experience_level: string;
  weekly_hours: number;
  target_weeks: number;
  interests: string[];
  preferred_formats: string[];
  skills: DraftSkill[];
  missing: string[];
}

export interface OnboardingReply {
  reply: string;
  draft: DraftProfile;
  ready: boolean;
  ai_source: AiSource;
}

export interface OnboardingResult {
  learner: Learner;
  path_version: number;
  summary: PathSummary;
  ai_source: AiSource;
}

export interface Evidence {
  type: string;
  detail: string;
  at: string;
}

export interface SkillState {
  skill_id: string;
  name: string;
  category: string;
  description: string;
  difficulty: number;
  self_reported: number | null;
  assessed: number | null;
  estimated: number;
  confidence: number;
  evidence: Evidence[];
  target: number | null;
  gap: number | null;
  status: SkillStatus | null;
  is_required: boolean;
}

export interface Profile {
  learner: Learner;
  skills: SkillState[];
  goal_title: string;
  goal_coverage: number;
  assessments_taken: number;
  resources_completed: number;
}

export interface Blocker {
  skill_id: string;
  name: string;
  current: number;
}

export interface GapItem {
  skill_id: string;
  name: string;
  category: string;
  description: string;
  difficulty: number;
  estimated_hours: number;
  current: number;
  target: number;
  gap: number;
  importance: number;
  priority: number;
  status: SkillStatus;
  readiness: number;
  confidence: number;
  origin: string;
  blockers: Blocker[];
  unlocks: string[];
  unlock_count: number;
}

export interface GapReport {
  goal_title: string;
  goal_coverage: number;
  items: GapItem[];
  priority_gaps: GapItem[];
  blocked: GapItem[];
  buckets: Record<string, string[]>;
}

export interface ScoreComponents {
  skill_gap: number;
  goal_relevance: number;
  prerequisite_fit: number;
  difficulty_fit: number;
  preference_fit: number;
  time_fit: number;
}

export interface ScoredResource {
  resource_id: string;
  title: string;
  description: string;
  type: string;
  provider: string;
  url: string;
  difficulty: number;
  minutes: number;
  learning_format: string;
  cost: string;
  provenance: string;
  is_remediation: boolean;
  primary_skill_id: string;
  primary_skill_name: string;
  coverage: number;
  score: number;
  components: ScoreComponents;
  adjustments: Record<string, number>;
  reasons: string[];
  status: ActivityStatus;
}

export interface PhaseSkill {
  skill_id: string;
  name: string;
  category: string;
  current: number;
  target: number;
  gap: number;
  status: SkillStatus;
  priority: number;
  hours: number;
  is_revision: boolean;
  blockers: Blocker[];
  unlocks: string[];
}

export interface Explanation {
  headline: string;
  bullets: string[];
  source: string;
}

export interface Phase {
  id: string;
  order: number;
  title: string;
  theme: string;
  skills: PhaseSkill[];
  resources: ScoredResource[];
  practice: ScoredResource | null;
  project: ScoredResource | null;
  assessment: { skill_id: string; skill_name: string } | null;
  milestone: string;
  estimated_hours: number;
  start_week: number;
  end_week: number;
  is_revision: boolean;
  explanation: Explanation;
  status: PhaseStatus;
  total_items: number;
  completed_items: number;
  progress: number;
}

export interface PathSummary {
  total_hours: number;
  total_weeks: number;
  weekly_hours: number;
  phase_count: number;
  skill_count: number;
  estimated_completion: string;
  goal_coverage: number;
  skipped_count: number;
  target_weeks: number;
  on_schedule: boolean;
  required_weekly_hours: number | null;
}

export interface NextAction {
  resource_id: string | null;
  title: string;
  type: string;
  provider: string;
  url: string;
  provenance: string;
  minutes: number;
  skill_id: string;
  skill_name: string;
  phase_title: string;
  phase_id: string;
  reasons: string[];
  blocker_note: string | null;
  status: ActivityStatus;
}

export interface RevisionChange {
  kind: string;
  skill_id: string | null;
  name: string | null;
  detail: string;
}

export interface Revision {
  id: string;
  from_version: number | null;
  to_version: number;
  trigger: string;
  headline: string;
  changes: RevisionChange[];
  created_at: string;
}

export interface SkippedSkill {
  skill_id: string;
  name: string;
  current: number;
  reason: string;
}

export interface LearningPath {
  path_id: string | null;
  version: number;
  goal_title: string;
  summary: PathSummary;
  phases: Phase[];
  skipped: SkippedSkill[];
  next_action: NextAction | null;
  latest_revision: Revision | null;
}

export interface DashboardStats {
  resources_completed: number;
  resources_in_progress: number;
  assessments_taken: number;
  hours_invested: number;
  skills_mastered: number;
  skills_tracked: number;
  items_total: number;
  items_completed: number;
  completion_pct: number;
  path_version: number;
}

export interface DashboardSkill {
  skill_id: string;
  name: string;
  category: string;
  current: number;
  target: number;
  gap: number;
  status: SkillStatus;
  confidence: number;
  assessed: number | null;
  self_reported: number | null;
}

export interface Dashboard {
  learner: Learner;
  goal_title: string;
  goal_coverage: number;
  summary: PathSummary;
  current_phase: Phase | null;
  next_action: NextAction | null;
  phases: Phase[];
  skills: DashboardSkill[];
  recently_improved: { skill_id: string; name: string; at: string; estimated: number }[];
  stats: DashboardStats;
  latest_revision: Revision | null;
  priority_gaps: GapItem[];
}

export interface AssessmentQuestion {
  question_id: string;
  skill_id: string;
  topic: string;
  difficulty: number;
  difficulty_label: string;
  prompt: string;
  options: string[];
  index: number;
  total: number;
}

export interface AssessmentStart {
  assessment_id: string;
  skill_id: string;
  skill_name: string;
  question: AssessmentQuestion;
}

export interface AssessmentResult {
  assessment_id: string;
  skill_id: string;
  score: number;
  weighted_accuracy: number;
  estimated_proficiency: number;
  question_count: number;
  highest_difficulty_passed: number;
  weak_topics: string[];
  strong_topics: string[];
  recommended_action: string;
  recommended_action_text: string;
  answers: { question_id: string; topic: string; difficulty: number; correct: boolean }[];
}

export interface AssessmentAdaptation {
  headline: string;
  path_version: number;
  revision: Revision | null;
  summary: PathSummary;
  explanation: string[];
}

export interface AssessmentAnswerResult {
  feedback: {
    question_id: string;
    correct: boolean;
    correct_index: number;
    explanation: string;
  };
  next_question: AssessmentQuestion | null;
  completed: boolean;
  result: AssessmentResult | null;
  adaptation: AssessmentAdaptation | null;
}

export interface AssessmentSummary {
  id: string;
  skill_id: string;
  skill_name: string;
  status: string;
  score: number | null;
  estimated_proficiency: number | null;
  weak_topics: string[];
  strong_topics: string[];
  completed_at: string | null;
}

export interface AdaptationResult {
  headline: string;
  path_version: number;
  revision: Revision | null;
  summary: PathSummary;
}

export interface AssistantAction {
  kind: string;
  skill_id: string | null;
  skill_name: string | null;
  value: number;
  headline: string;
  path_version: number | null;
}

export interface AssistantResponse {
  reply: string;
  action: AssistantAction | null;
  adapted: boolean;
  revision: Revision | null;
  ai_source: AiSource;
  suggestions: string[];
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  actions: AssistantAction[];
  created_at: string;
}

export interface JobMatchedSkill {
  skill_id: string;
  name: string;
  category: string;
  importance: number;
  target: number;
  current: number;
  gap: number;
  status: SkillStatus;
  evidence: string;
  blockers: Blocker[];
}

export interface JobAnalysis {
  job_id: string;
  title: string;
  seniority: string;
  ai_source: AiSource;
  matched: JobMatchedSkill[];
  unmatched_terms: string[];
  satisfied: JobMatchedSkill[];
  missing: JobMatchedSkill[];
  partial: JobMatchedSkill[];
  readiness: number;
  roadmap_preview: Phase[];
  estimated_weeks: number;
  is_active_goal: boolean;
}

export interface JobSummary {
  id: string;
  title: string;
  company: string;
  skill_count: number;
  extraction_source: string;
  created_at: string | null;
  is_active_goal: boolean;
}

export interface Recommendations {
  skill_id: string | null;
  items: ScoredResource[];
  weights: Record<string, number>;
}

export interface Activity {
  resource_id: string;
  status: ActivityStatus;
  minutes_spent: number;
  rating: number | null;
  difficulty_feedback: string | null;
  completed_at: string | null;
}

export interface ActivityResult {
  resource_id: string;
  status: ActivityStatus;
  rating: number | null;
  difficulty_feedback: string | null;
  adapted: boolean;
  revision: Revision | null;
  path_version: number | null;
}

export interface CatalogSkill {
  id: string;
  name: string;
  category: string;
  description: string;
  difficulty: number;
  estimated_hours: number;
  topics: string[];
  prerequisites: string[];
  unlocks: string[];
  depth: number;
}
