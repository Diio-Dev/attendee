from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

from bots.bot_controller.bot_controller import BotController
from bots.models import Bot, Credentials, Organization, Project

User = get_user_model()


class ExternalMediaStorageCredentialsViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.organization = Organization.objects.create(name="Test Organization")
        self.user = User.objects.create_user(username="testuser", email="test@example.com", password="testpass123", organization=self.organization)
        self.project = Project.objects.create(name="Test Project", organization=self.organization)
        self.client.force_login(self.user)

    def post_credentials(self, **fields):
        data = {"credential_type": Credentials.CredentialTypes.EXTERNAL_MEDIA_STORAGE, "access_key_id": "", "access_key_secret": "", "endpoint_url": "", "region_name": ""}
        data.update(fields)
        return self.client.post(reverse("projects:create-credentials", args=[self.project.object_id]), data)

    def saved_credentials(self):
        record = Credentials.objects.filter(project=self.project, credential_type=Credentials.CredentialTypes.EXTERNAL_MEDIA_STORAGE).first()
        return record.get_credentials() if record else None

    def test_saves_region_without_access_keys(self):
        response = self.post_credentials(region_name="us-west-2")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.saved_credentials()["region_name"], "us-west-2")
        self.assertFalse(self.saved_credentials()["access_key_id"])
        self.assertFalse(self.saved_credentials()["access_key_secret"])

    def test_saves_access_keys(self):
        response = self.post_credentials(access_key_id="AKIA", access_key_secret="secret", region_name="us-west-2")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.saved_credentials()["access_key_id"], "AKIA")
        self.assertEqual(self.saved_credentials()["access_key_secret"], "secret")

    def test_rejects_access_key_id_without_secret(self):
        response = self.post_credentials(access_key_id="AKIA", region_name="us-west-2")

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(self.saved_credentials())

    def test_rejects_secret_without_access_key_id(self):
        response = self.post_credentials(access_key_secret="secret", region_name="us-west-2")

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(self.saved_credentials())

    def test_rejects_missing_region_and_endpoint(self):
        response = self.post_credentials()

        self.assertEqual(response.status_code, 400)
        self.assertIsNone(self.saved_credentials())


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
