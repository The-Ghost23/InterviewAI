export type Preferences = { role: string; topic: string; difficulty: string; question_count: number; practice_focus?: string; resume_text?: string; job_description?: string }
export type Feedback = {
  technical_accuracy: number; completeness: number; clarity: number; reasoning: number; score: number
  strengths: string[]; missing_concepts: string[]; suggestions: string[]
}
export type Turn = { question_number: number; question: string; answer: string; feedback: Feedback }
export type Session = Preferences & {
  id: string; created_at: string; question_number: number; question: string; model: string
  status: 'awaiting_answer' | 'feedback' | 'completed'; history: Turn[]
  summary: { answered: number; overall_score: number; category_scores: Record<string, number>; suggestions: string[] } | null
}

export type StorageStatus = { backend: string; persistent: boolean; ready: boolean }

export type PlanEvidence = { question_number: number; question: string }
export type PracticePlan = {
  session_id: string; topic: string; answered: number; basis: string; disclosure: string
  strengths: { note: string; evidence: PlanEvidence[] }[]
  tasks: { id: number; observation: string; basis: string; evidence: PlanEvidence[]; steps: string[]; practice: Preferences }[]
}
