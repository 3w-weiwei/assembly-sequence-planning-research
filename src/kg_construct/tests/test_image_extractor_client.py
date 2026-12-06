import unittest
from types import SimpleNamespace

from kg_construct.config import LLMConfig
from kg_construct.extractors.image_extractor import ImageExtractor


class ImageExtractorClientTests(unittest.TestCase):
    def test_openai_client_disables_nested_retries_and_bounds_timeout(self):
        extractor = ImageExtractor(
            LLMConfig(api_key="test-key", base_url="https://example.test/v1", model="test-model")
        )

        client = extractor._get_openai_client()

        self.assertEqual(client.max_retries, 0)
        read_timeout = client.timeout if isinstance(client.timeout, (int, float)) else client.timeout.read
        self.assertLessEqual(read_timeout, 60)

    def test_vlm_uses_prompt_json_without_unsupported_json_object_parameter(self):
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            message = SimpleNamespace(content='{"drawing_type":"part_drawing"}')
            return SimpleNamespace(choices=[SimpleNamespace(message=message)])

        extractor = ImageExtractor(
            LLMConfig(api_key="test-key", base_url="https://example.test/v1", model="test-model")
        )
        extractor._openai_client = SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )

        raw = extractor._invoke_vlm("return json", "data:image/jpeg;base64,AA==", json_mode=True)

        self.assertIn("drawing_type", raw)
        self.assertNotIn("response_format", calls[0])
        self.assertEqual(calls[0]["max_tokens"], 4096)

    def test_repairs_minor_vlm_json_syntax_errors(self):
        payload = ImageExtractor._parse_json(
            '{"drawing_type":"part_drawing" "description":"虎钳零件图"}'
        )

        self.assertEqual(payload["drawing_type"], "part_drawing")


if __name__ == "__main__":
    unittest.main()
