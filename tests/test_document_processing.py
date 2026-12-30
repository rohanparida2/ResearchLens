import asyncio
import io
import tempfile
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

import httpx
import pymupdf
from fastapi import HTTPException
from starlette.datastructures import UploadFile
from openai import APIStatusError

from app.core.config import settings
from app.core import config
from app.api.routes.documents import process_document_background, retry_document_analysis
from app.services.ai_service import GEMINI_BASE_URL, _chat, get_client
from app.services.file_service import save_upload
from app.services.pdf_service import extract_pdf


def make_pdf(text: str = "ResearchLens test document") -> bytes:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    content = document.tobytes()
    document.close()
    return content


class DocumentUploadTests(unittest.TestCase):
    def setUp(self):
        self.upload_dir = tempfile.TemporaryDirectory()
        self.upload_dir_patch = patch.object(settings, "UPLOAD_DIR", Path(self.upload_dir.name))
        self.upload_dir_patch.start()

    def tearDown(self):
        self.upload_dir_patch.stop()
        self.upload_dir.cleanup()

    def upload(self, filename: str, content: bytes):
        file = UploadFile(filename=filename, file=io.BytesIO(content))
        return asyncio.run(save_upload(file, user_id=1))

    def test_valid_pdf_is_saved_and_text_is_extractable(self):
        uploaded = self.upload("paper.pdf", make_pdf("ResearchLens extraction test"))

        extracted = extract_pdf(uploaded["file_path"])

        self.assertEqual(extracted.page_count, 1)
        self.assertIn("ResearchLens extraction test", extracted.full_text)

    def test_corrupted_pdf_is_rejected_before_save(self):
        with self.assertRaises(HTTPException) as raised:
            self.upload("corrupt.pdf", b"%PDF-1.7 not a valid PDF structure")

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail, "The PDF is corrupted or unreadable.")

    def test_empty_file_and_unsupported_type_are_rejected(self):
        with self.assertRaises(HTTPException) as empty:
            self.upload("empty.pdf", b"")
        self.assertEqual(empty.exception.status_code, 400)
        self.assertIn("empty", empty.exception.detail.lower())

        with self.assertRaises(HTTPException) as unsupported:
            self.upload("paper.exe", b"not a supported document")
        self.assertEqual(unsupported.exception.status_code, 400)

    def test_scanned_or_image_only_pdf_has_actionable_extraction_error(self):
        document = pymupdf.open()
        document.new_page()
        path = Path(self.upload_dir.name) / "image-only.pdf"
        document.save(path)
        document.close()

        with self.assertRaisesRegex(ValueError, "OCR is not currently supported"):
            extract_pdf(str(path))


class LLMErrorTests(unittest.TestCase):
    def test_settings_use_project_root_env_path(self):
        self.assertEqual(config.ENV_FILE, Path(config.__file__).resolve().parents[3] / ".env")

    def test_settings_reload_reads_env_values_into_shared_settings(self):
        env_values = {
            "AI_PROVIDER": "gemini",
            "GEMINI_API_KEY": "fresh-test-key",
            "GEMINI_MODEL": "gemini-test-model",
        }
        try:
            with patch.dict(config._PROCESS_ENV, {}, clear=True), patch(
                "app.core.config.dotenv_values", return_value=env_values
            ):
                settings.reload_ai_settings()
                self.assertEqual(settings.GEMINI_API_KEY, "fresh-test-key")
                self.assertEqual(settings.GEMINI_MODEL, "gemini-test-model")
        finally:
            settings.reload_ai_settings()

    def test_quota_error_is_reported_without_raw_provider_payload(self):
        request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
        response = httpx.Response(429, request=request)
        provider_error = APIStatusError(
            "provider quota error",
            response=response,
            body={
                "type": "insufficient_quota",
                "code": "credit_balance_exhausted",
                "message": "provider quota error",
            },
        )
        client = unittest.mock.Mock()
        client.chat.completions.create.side_effect = provider_error

        with patch.object(settings, "AI_PROVIDER", "openai"), patch(
            "app.services.ai_service.get_client", return_value=client
        ):
            with self.assertRaisesRegex(RuntimeError, "no remaining credits") as raised:
                _chat([{"role": "user", "content": "test"}])

        self.assertNotIn("provider quota error", str(raised.exception))

    def test_gemini_client_uses_openai_compatible_endpoint(self):
        with (
            patch("app.services.ai_service._client", None),
            patch("app.services.ai_service.OpenAI") as openai_client,
            patch.object(settings, "AI_PROVIDER", "gemini"),
            patch.object(settings, "GEMINI_API_KEY", "test-gemini-key"),
        ):
            client = get_client()

        openai_client.assert_called_once_with(
            api_key="test-gemini-key",
            base_url=GEMINI_BASE_URL,
        )
        self.assertIs(client, openai_client.return_value)

    def test_gemini_chat_uses_configured_model(self):
        client = unittest.mock.Mock()
        client.chat.completions.create.return_value = unittest.mock.Mock(
            choices=[
                unittest.mock.Mock(
                    message=unittest.mock.Mock(content="ok")
                )
            ]
        )

        with (
            patch.object(settings, "AI_PROVIDER", "gemini"),
            patch.object(settings, "GEMINI_MODEL", "gemini-test-model"),
            patch("app.services.ai_service.get_client", return_value=client),
        ):
            result = _chat([{"role": "user", "content": "test"}])

        self.assertEqual(result, "ok")
        self.assertEqual(
            client.chat.completions.create.call_args.kwargs["model"],
            "gemini-test-model",
        )

    def test_missing_gemini_key_has_setup_guidance(self):
        with (
            patch("app.services.ai_service._client", None),
            patch.object(settings, "AI_PROVIDER", "gemini"),
            patch.object(settings, "GEMINI_API_KEY", ""),
        ):
            with self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY"):
                get_client()

    def test_gemini_quota_error_names_provider_and_limit(self):
        request = httpx.Request("POST", "https://generativelanguage.googleapis.com/")
        response = httpx.Response(429, request=request)
        provider_error = APIStatusError(
            "quota exceeded",
            response=response,
            body={"error": {"status": "RESOURCE_EXHAUSTED"}},
        )
        client = unittest.mock.Mock()
        client.chat.completions.create.side_effect = provider_error

        with patch.object(settings, "AI_PROVIDER", "gemini"), patch(
            "app.services.ai_service.get_client", return_value=client
        ):
            with self.assertRaisesRegex(RuntimeError, "Gemini API quota") as raised:
                _chat([{"role": "user", "content": "test"}])

        self.assertNotIn("quota exceeded", str(raised.exception))

    def test_provider_error_includes_model_or_request_detail(self):
        request = httpx.Request("POST", "https://generativelanguage.googleapis.com/")
        response = httpx.Response(400, request=request)
        provider_error = APIStatusError(
            "bad request",
            response=response,
            body={"error": {"message": "Model gemini-invalid was not found."}},
        )
        client = unittest.mock.Mock()
        client.chat.completions.create.side_effect = provider_error

        with patch.object(settings, "AI_PROVIDER", "gemini"), patch(
            "app.services.ai_service.get_client", return_value=client
        ):
            with self.assertRaisesRegex(RuntimeError, "Model gemini-invalid was not found"):
                _chat([{"role": "user", "content": "test"}])


class DocumentRetryTests(unittest.TestCase):
    def test_retry_clears_partial_data_and_schedules_processing(self):
        document = SimpleNamespace(
            id=8,
            status="error",
            error_message="Old provider error",
            analyzed_at=object(),
            sections=[],
            analysis=object(),
            keywords=[],
            citations=[],
            chunks=[],
            doc_authors=[],
        )
        background_tasks = unittest.mock.Mock()

        with (
            patch("app.api.routes.documents._get_user_doc", return_value=document),
            patch("app.api.routes.documents.get_client") as get_client_mock,
            patch("app.api.routes.documents.delete_vector_index") as delete_index,
        ):
            result = retry_document_analysis(
                document_id=8,
                background_tasks=background_tasks,
                db=unittest.mock.Mock(),
                current_user=SimpleNamespace(id=1),
            )

        get_client_mock.assert_called_once_with(refresh=True)
        delete_index.assert_called_once_with(8)
        self.assertEqual(document.status, "uploaded")
        self.assertIsNone(document.error_message)
        self.assertIsNone(document.analyzed_at)
        background_tasks.add_task.assert_called_once_with(process_document_background, 8)
        self.assertEqual(result["status"], "uploaded")

    def test_retry_surfaces_missing_provider_key_as_service_unavailable(self):
        document = SimpleNamespace(id=8, status="error")
        with (
            patch("app.api.routes.documents._get_user_doc", return_value=document),
            patch(
                "app.api.routes.documents.get_client",
                side_effect=RuntimeError("Set GEMINI_API_KEY"),
            ),
        ):
            with self.assertRaises(HTTPException) as raised:
                retry_document_analysis(
                    document_id=8,
                    background_tasks=unittest.mock.Mock(),
                    db=unittest.mock.Mock(),
                    current_user=SimpleNamespace(id=1),
                )

        self.assertEqual(raised.exception.status_code, 503)
        self.assertIn("GEMINI_API_KEY", raised.exception.detail)


if __name__ == "__main__":
    unittest.main()
