import unittest
from types import SimpleNamespace

from kg_construct.config import LLMConfig
from kg_construct.processors.llm_extractor import LLMExtractor


class _SequencedCompletions:
    def __init__(self, contents):
        self._contents = iter(contents)
        self.call_count = 0
        self.calls = []

    def create(self, **kwargs):
        self.call_count += 1
        self.calls.append(kwargs)
        content = next(self._contents)
        message = SimpleNamespace(content=content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class _FakeClient:
    def __init__(self, contents):
        self.completions = _SequencedCompletions(contents)
        self.chat = SimpleNamespace(completions=self.completions)


class RemoteExtractionRetryTests(unittest.TestCase):
    def test_openai_client_disables_nested_retries_and_bounds_timeout(self):
        extractor = LLMExtractor(
            LLMConfig(api_key="test-key", base_url="https://example.test/v1", model="test-model")
        )

        client = extractor._get_client()

        self.assertEqual(client.max_retries, 0)
        read_timeout = client.timeout if isinstance(client.timeout, (int, float)) else client.timeout.read
        self.assertLessEqual(read_timeout, 60)

    def test_retries_empty_response_before_accepting_valid_json(self):
        text = "装入螺钉"
        client = _FakeClient(
            [
                "",
                (
                    '{"extractions":['
                    '{"extraction_class":"action_or_process",'
                    '"extraction_text":"装入","char_interval":{"start":0,"end":2}}'
                    '],"open_knowledge":[]}'
                ),
            ]
        )
        extractor = LLMExtractor(
            LLMConfig(api_key="test-key", base_url="https://example.test/v1", model="test-model")
        )
        extractor._client = client

        result = extractor.extract_from_text(text, chunk_id="chunk-1", file_path="doc.txt")

        self.assertEqual(client.completions.call_count, 2)
        self.assertEqual([item.extraction_text for item in result.extractions], ["装入"])

    def test_retries_invalid_json_before_accepting_valid_json(self):
        text = "拧紧螺钉"
        client = _FakeClient(
            [
                "not-json",
                (
                    '{"extractions":['
                    '{"extraction_class":"action_or_process",'
                    '"extraction_text":"拧紧","char_interval":{"start":0,"end":2}}'
                    '],"open_knowledge":[]}'
                ),
            ]
        )
        extractor = LLMExtractor(
            LLMConfig(api_key="test-key", base_url="https://example.test/v1", model="test-model")
        )
        extractor._client = client

        result = extractor.extract_from_text(text, chunk_id="chunk-2", file_path="doc.txt")

        self.assertEqual(client.completions.call_count, 2)
        self.assertEqual([item.extraction_text for item in result.extractions], ["拧紧"])


    def test_uses_prompt_json_and_bounded_output_without_json_object_parameter(self):
        client = _FakeClient(['{"extractions":[],"open_knowledge":[]}'])
        extractor = LLMExtractor(
            LLMConfig(api_key="test-key", base_url="https://example.test/v1", model="test-model")
        )
        extractor._client = client

        extractor.extract_from_text("assembly note", chunk_id="chunk-3", file_path="doc.txt")

        request = client.completions.calls[0]
        self.assertNotIn("response_format", request)
        self.assertEqual(request["max_tokens"], 2048)

    def test_repairs_minor_json_syntax_errors_from_compatible_models(self):
        payload = LLMExtractor._parse_json(
            '{"extractions":[{"extraction_class":"material_or_part" '
            '"extraction_text":"螺杆"}],"open_knowledge":[]}'
        )

        self.assertEqual(payload["extractions"][0]["extraction_text"], "螺杆")


if __name__ == "__main__":
    unittest.main()
