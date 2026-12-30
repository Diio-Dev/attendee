from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from bots.automatic_leave_configuration import AutomaticLeaveConfiguration
from bots.bot_adapter import BotAdapter
from bots.web_bot_adapter import WebBotAdapter
from bots.zoom_bot_adapter.zoom_bot_adapter import ZoomBotAdapter

JOINED_AT = 1000
CONFIGURATION = AutomaticLeaveConfiguration(wait_for_host_to_start_meeting_timeout_seconds=500, only_participant_in_meeting_timeout_seconds=2, bot_keywords=["otter.ai"])


class NobodyJoinedAutoLeaveTests:
    def setUp(self):
        self.adapter = self.build_adapter()
        self.adapter.automatic_leave_configuration = CONFIGURATION
        self.adapter.cleaned_up = False
        self.adapter.only_one_participant_in_meeting_at = None
        self.adapter.silence_detection_activated = False
        self.adapter.silence_pending_logged_for_last_audio_at = None
        self.adapter.joined_at = JOINED_AT
        self.adapter.send_message_callback = MagicMock()
        self.set_last_audio_at(None)
        self.add_participant("bot", "diio", is_the_bot=True)

    def check_at(self, now):
        with patch("time.time", return_value=now):
            self.adapter.check_auto_leave_conditions()

    def leave_reasons(self):
        return [call.args[0].get("leave_reason") for call in self.adapter.send_message_callback.call_args_list]

    def test_leaves_once_the_wait_is_over(self):
        self.check_at(JOINED_AT + 500)
        self.assertEqual(self.leave_reasons(), [])

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [BotAdapter.LEAVE_REASON.AUTO_LEAVE_ONLY_PARTICIPANT_IN_MEETING])

    def test_leaves_when_only_another_bot_joined(self):
        self.add_participant("other", "otter.ai", is_the_bot=False)

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [BotAdapter.LEAVE_REASON.AUTO_LEAVE_ONLY_PARTICIPANT_IN_MEETING])

    def test_stays_when_someone_joined(self):
        self.add_participant("person", "Ana", is_the_bot=False)

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [])

    def test_stays_while_there_is_audio_from_people_it_cannot_see(self):
        self.set_last_audio_at(JOINED_AT + 400)

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [])

        self.check_at(JOINED_AT + 901)
        self.assertEqual(self.leave_reasons(), [BotAdapter.LEAVE_REASON.AUTO_LEAVE_ONLY_PARTICIPANT_IN_MEETING])

    def test_stays_when_the_participant_list_is_empty(self):
        self.clear_participants()

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [])

    def test_waits_from_the_moment_it_joins(self):
        self.adapter.joined_at = None

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [])


class WebBotAdapterNobodyJoinedAutoLeaveTest(NobodyJoinedAutoLeaveTests, SimpleTestCase):
    def build_adapter(self):
        adapter = object.__new__(WebBotAdapter)
        adapter.left_meeting = False
        adapter.check_domain_allow_list_violation = MagicMock()
        adapter.participants_info = {}
        adapter.participant_uuids_that_were_ever_in_meeting = set()
        return adapter

    def add_participant(self, uuid, name, is_the_bot):
        self.adapter.participants_info[uuid] = {"fullName": name, "isCurrentUser": is_the_bot, "active": True}
        self.adapter.participant_uuids_that_were_ever_in_meeting.add(uuid)

    def clear_participants(self):
        self.adapter.participants_info = {}

    def set_last_audio_at(self, value):
        self.adapter.last_audio_message_processed_time = value


class ZoomBotAdapterNobodyJoinedAutoLeaveTest(NobodyJoinedAutoLeaveTests, SimpleTestCase):
    def build_adapter(self):
        adapter = object.__new__(ZoomBotAdapter)
        adapter.requested_leave = False
        adapter.is_webinar = False
        adapter._participant_cache = {}
        return adapter

    def add_participant(self, uuid, name, is_the_bot):
        self.adapter._participant_cache[uuid] = {"participant_full_name": name, "participant_is_the_bot": is_the_bot}

    def clear_participants(self):
        self.adapter._participant_cache = {}

    def set_last_audio_at(self, value):
        self.adapter.last_audio_received_at = value

    def test_stays_in_a_webinar_where_it_cannot_see_the_attendees(self):
        self.adapter.is_webinar = True

        self.check_at(JOINED_AT + 501)
        self.assertEqual(self.leave_reasons(), [])
