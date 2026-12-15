from unittest.mock import MagicMock, patch

from django.test import TestCase

from bots.bot_controller.bot_controller import BotController
from bots.models import Bot, Credentials, Organization, Project


class ExternalMediaStorageUploadTest(TestCase):
    def setUp(self):
        organization = Organization.objects.create(name="Test Organization")
        self.project = Project.objects.create(name="Test Project", organization=organization)
        self.bot = Bot.objects.create(
            name="Test Bot",
            project=self.project,
            meeting_url="https://meet.google.com/abc-defg-hij",
            settings={"external_media_storage_settings": {"bucket_name": "app-bucket", "recording_file_name": "meetings/recording.mp4"}},
        )
        self.controller = object.__new__(BotController)
        self.controller.bot_in_db = self.bot
        self.controller.get_recording_file_location = MagicMock(return_value="/tmp/recording.mp4")

    def save_credentials(self, credentials):
        record = Credentials.objects.create(project=self.project, credential_type=Credentials.CredentialTypes.EXTERNAL_MEDIA_STORAGE)
        record.set_credentials(credentials)

    @patch("bots.bot_controller.bot_controller.S3FileUploader")
    def test_blank_access_keys_reach_boto3_as_none(self, MockS3FileUploader):
        self.save_credentials({"access_key_id": "", "access_key_secret": "", "endpoint_url": "", "region_name": "us-west-2"})

        self.controller.upload_recording_to_external_media_storage_if_enabled()

        MockS3FileUploader.assert_called_once()
        uploader_kwargs = MockS3FileUploader.call_args.kwargs
        self.assertEqual(uploader_kwargs["bucket"], "app-bucket")
        self.assertEqual(uploader_kwargs["filename"], "meetings/recording.mp4")
        self.assertEqual(uploader_kwargs["region_name"], "us-west-2")
        self.assertIsNone(uploader_kwargs["endpoint_url"])
        self.assertIsNone(uploader_kwargs["access_key_id"])
        self.assertIsNone(uploader_kwargs["access_key_secret"])
        MockS3FileUploader.return_value.upload_file.assert_called_once_with("/tmp/recording.mp4")

    @patch("bots.bot_controller.bot_controller.S3FileUploader")
    def test_access_keys_reach_boto3(self, MockS3FileUploader):
        self.save_credentials({"access_key_id": "AKIA", "access_key_secret": "secret", "endpoint_url": "", "region_name": "us-west-2"})

        self.controller.upload_recording_to_external_media_storage_if_enabled()

        self.assertEqual(MockS3FileUploader.call_args.kwargs["access_key_id"], "AKIA")
        self.assertEqual(MockS3FileUploader.call_args.kwargs["access_key_secret"], "secret")
