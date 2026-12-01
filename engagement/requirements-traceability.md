# 요구사항 추적표

요구사항마다 구현 위치와 검증 테스트(`tests/unit/test_domain.py`)를 연결합니다. 상태: ✅ 구현·검증 · 🔶 부분 · ⏳ 운영 전환 시

## RFP 개선 방향 (RFP 9쪽)

| 요구사항 | 구현 | 화면 | 테스트 | 상태 |
|---|---|---|---|---|
| 참가자 기록을 한곳에 | `connectors/customer_files`, `core/records` | 연락처 · 계정 | `test_registry_counts_match_source`, `test_company_variants_collapse`, `test_contacts_match_by_name_and_company_not_name_alone` | ✅ |
| 감사 인사와 설문이 제때 | `core/pipeline.close_event` (D+1) | 행사 여정 | `test_approved_drafts_are_not_overwritten` | ✅ |
| **받는 사람에게 맞춘 연락** (가장 중요) | `core/drafts`, `core/content`, `core/style` | 검토함 (미리 보기 · 이렇게 쓴 이유) | `test_question_is_answered_first`, `test_repeat_attendee_is_recognised`, `test_all_generated_drafts_pass_style_check`, `test_articles_are_published_before_send_date` | ✅ |
| 수신 동의자에게만 마케팅 | `core/drafts`, `deployments/ieum/config/policies.yaml` | 정책 | `test_no_marketing_content_without_consent`, `test_absent_without_consent_gets_nothing` | ✅ |
| 발행한 글이 참가자에게 | `core/content`, D+14 후속 글, `core/newsletter` | 콘텐츠 | `test_followup_never_repeats_an_article_and_respects_gap`, `test_newsletter_only_goes_to_consenting_people_and_matches_topic` | ✅ |
| 영업 담당에게 맥락과 함께 | `core/scoring`, `core/sales`, `core/ontology` | 리드 | `test_handoff_card_explains_the_score`, `test_each_contact_is_handed_off_once` | ✅ |
| 어느 행사에서 문의가 나왔는지 | `core/analytics` | 분석 | `test_upcoming_event_is_not_in_results_before_it_happens` | 🔶 문의 결과 데이터가 쌓이면 행사별 전환으로 확장 |
| 승인은 사람이 | `core/policy`, 검토함 | 검토함 | `test_policy_levels`, `test_blocked_message_cannot_be_approved_via_api`, `test_unreviewed_answers_need_review` | ✅ |

## 고객 통화 요구 (2026-11-29)

| 요구사항 | 구현 | 테스트 | 상태 |
|---|---|---|---|
| 기존 신청 시스템에 붙이기 | `connectors/registration_admin`, `POST /api/integrations/registrations/{행사}` | `test_integration_checkin_note_flow` | ✅ 데모 시뮬레이션 · ⏳ 실제 어드민 웹훅 설정 |
| 영업 사항은 마케팅이 답하지 않음 | `question_map.yaml` `needs_sales`, `core/drafts` | `test_question_is_answered_first`, `test_sales_questions_are_handed_off` | ✅ (범위는 고객 확인 필요) |
| 고객 기준 우선순위 | `deployments/ieum/config/scoring.yaml` tiers, `core/scoring` | `test_tiers_follow_client_priority_order`, `test_contact_requests_are_handed_off_from_the_response_date` | ✅ |
| 체크인에서 시작, 종료 버튼으로 진행 | 현장 운영 · 체크인 화면, `core/pipeline` | `test_integration_checkin_note_flow`, `tests/e2e/demo_flow.py` | ✅ |
| 설문을 감사 메일에도 | `core/drafts` 개인별 설문 링크 | `test_question_is_answered_first` (본문 구성) | ✅ |

## 우리가 더한 것 (근거: 데이터 진단)

| 항목 | 구현 | 테스트 | 상태 |
|---|---|---|---|
| 리드 판단에 미래 신호를 쓰지 않음 | `core/scoring` | `test_score_ignores_future_signals` | ✅ |
| 7일 발송 간격 | `core/pipeline.respect_gap` | `test_respect_gap_moves_past_clashes` | ✅ |
| 온톨로지 추론 (설명 · 접근 방식) | `core/ontology`, `deployments/ieum/config/ontology.yaml` | `test_ontology_mappings_cover_the_data`, `test_insight_paths_explain_the_stage`, `test_next_action_never_discourages_contact` | ✅ 매핑은 검수 전 |
| 구매 위원회 · 초대 추천 | `core/ontology.invite_recommendations`, `core/pipeline.create_invites` | `test_buying_committee_gaps`, `test_invite_recommendations_follow_the_rules`, `test_invite_drafts_pass_style_and_hide_colleagues`, `test_invites_respect_gap_and_event_deadline` | ✅ |
| 데모 가정은 성과에서 제외 | `core/analytics.is_simulated` | `test_simulated_lead_closures_are_excluded_from_sla` | ✅ |
| 현장 메모 속 요청을 P1로 (체크 누락 대비) | `agents/note_triage`, `scoring.score` | `test_note_request_makes_p1_without_the_checkbox`, `test_note_rules_find_explicit_requests_and_respect_negation`, `test_note_llm_output_must_quote_the_note` | ✅ 규칙, LLM 둘 다 |
| 새 사전 질문 분류 (E07 이후) | `agents/question_triage`, `store.question_triage`, 연동 수신 시 자동 실행 | `test_question_kind_decides_needs_sales_not_the_model`, `test_confirmed_triage_feeds_personalisation`, `test_triaged_question_reaches_the_registry` | 🔶 검수 화면은 다음 작업 (API는 있음) |
| 연동 서명, 재시도 안전, 감사 기록 | `connectors/registration_admin`, `store.audit`, `idempotency` | `test_signature_is_required_only_when_secret_is_set`, `test_idempotency_and_audit`, `test_api_rejects_unsigned_requests_when_secret_is_set` | ✅ |
| LLM 제공자 3종 (키 없으면 규칙) | `agents/llm` | `test_openai_tool_loop_passes_reasoning_back_and_disables_store`, `test_gemini_keeps_thought_signature`, `test_provider_error_falls_back_to_rules`, `test_provider_selection` | ✅ 실제 API 호출은 키를 넣은 환경에서 확인 필요 |
| 메일 발송 도구 연동 | `core/pipeline.send_approved` (지금은 `var/outbox` 기록) | — | ⏳ |
