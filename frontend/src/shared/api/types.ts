export type ContestStatus = "DRAFT" | "SCHEDULED" | "ACTIVE" | "PAUSED" | "FINISHED" | "CANCELLED";
export type ReferralStatus = "PENDING" | "VALID" | "INACTIVE" | "REJECTED";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface Admin {
  id: number;
  username: string;
  full_name: string | null;
  telegram_id: number | null;
  role: "super_admin" | "admin" | "moderator";
  role_title: string;
  permissions: string[];
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  expires_in: number;
  admin: Admin;
}

export interface Contest {
  id: number;
  title: string;
  description: string | null;
  rules_text: string | null;
  banner_url: string | null;
  status: ContestStatus;
  start_at: string | null;
  end_at: string | null;
  timezone: string;
  language: string;
  min_referrals: number;
  winners_count: number;
  allow_pre_registration: boolean;
  show_countdown: boolean;
  freeze_on_end: boolean;
  restore_referrals_on_rejoin: boolean;
  require_subscription_for_eligibility: boolean;
  allow_foreign_contact: boolean;
  unique_phone: boolean;
  created_at: string;
  updated_at: string;
  participants_count: number | null;
  eligible_count: number | null;
}

export interface Channel {
  id: number;
  contest_id: number;
  title: string;
  chat_id: number | null;
  username: string | null;
  invite_url: string;
  is_active: boolean;
  sort_order: number;
  bot_is_admin: boolean | null;
  last_verified_at: string | null;
}

export interface Participant {
  id: number;
  contest_id: number;
  user_id: number;
  telegram_id: number;
  username: string | null;
  first_name: string | null;
  last_name: string | null;
  full_name: string | null;
  phone: string | null;
  avatar_url: string | null;
  registered_at: string | null;
  created_at: string;
  step: string;
  referral_code: string;
  referral_link: string;
  total_invited: number;
  valid_referrals: number;
  invalid_referrals: number;
  is_eligible: boolean;
  is_subscribed: boolean;
  subscription_checked_at: string | null;
  is_blocked: boolean;
  blocked_reason: string | null;
  status: string;
}

export interface MiniParticipant {
  id: number;
  telegram_id: number;
  username: string | null;
  full_name: string | null;
  avatar_url: string | null;
  valid_referrals?: number;
  status?: ReferralStatus;
  referral_status?: ReferralStatus;
  referral_id?: number;
  created_at?: string;
}

export interface Referral {
  id: number;
  contest_id: number;
  status: ReferralStatus;
  status_reason: string | null;
  created_at: string;
  validated_at: string | null;
  invalidated_at: string | null;
  inviter: MiniParticipant;
  invited: MiniParticipant;
}

export interface ReferralHistory {
  id: number;
  old_status: string | null;
  new_status: string;
  reason: string | null;
  created_at: string;
}

export interface Winner {
  position: number;
  participant_id: number;
  telegram_id: number;
  username: string | null;
  full_name: string | null;
  first_name: string | null;
  phone: string | null;
  avatar_url: string | null;
  valid_referrals: number;
  /** Plain text the admin sends from their own account. */
  congrats_text: string;
  /** The prize message the bot sends by itself. NONE: drawn before that existed. */
  notify_status: "NONE" | "PENDING" | "SENT" | "FAILED";
  notify_error: string | null;
}

export interface SkippedContender {
  order: number;
  participant_id: number;
  telegram_id: number | null;
  username: string | null;
  full_name: string | null;
  reason: "blocked" | "left_channel";
}

export interface Draw {
  skipped: SkippedContender[];
  id: number;
  contest_id: number;
  status: "COMPLETED" | "CONFIRMED";
  winners_requested: number;
  eligible_count: number;
  total_participants: number;
  min_referrals_at_draw: number;
  algorithm: string;
  snapshot_hash: string;
  seed: string | null;
  drawn_at: string;
  confirmed_at: string | null;
  initiated_by: string | null;
  winners: Winner[];
}

export interface EligibleSummary {
  contest_id: number;
  contest_title: string;
  status: ContestStatus;
  total_participants: number;
  eligible_count: number;
  min_referrals: number;
  winners_count: number;
  can_draw: boolean;
  existing_draw_id: number | null;
  drawn_count: number;
  winners_limit: number;
  /** Username whose chat the winners' prize button opens. */
  prize_contact: string | null;
}

export interface Summary {
  contest_id: number;
  status: ContestStatus;
  started_bot: number;
  total_participants: number;
  valid_participants: number;
  eligible_participants: number;
  total_referrals: number;
  active_referrals: number;
  invalid_referrals: number;
  pending_referrals: number;
  conversion_rate: number;
  referral_conversion_rate: number;
  progress_percent: number | null;
  min_referrals: number;
  winners_count: number;
}

export interface DayPoint {
  date: string;
  value: number;
}

export interface MessageItem {
  key: string;
  title: string;
  default_text: string;
  global_text: string | null;
  global_id: number | null;
  contest_text: string | null;
  contest_id_override: number | null;
  effective_text: string;
}

export interface Role {
  id: number;
  name: string;
  title: string;
  permissions: string[];
}

export interface SystemSetting {
  key: string;
  value: unknown;
  description: string | null;
  updated_at: string | null;
}

export interface ActivityLog {
  id: number;
  admin_id: number | null;
  admin_username: string | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}
