import json
import sys
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from uuid import uuid4

from langchain_core.messages import AIMessage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from agent import brain, observability
from agent.settings import Settings


class FakeObservation:
    def __init__(self, name, input_value, output, session_id):
        self.name = name
        self.input = input_value
        self.output = output
        self.session_id = session_id
        self.updates = []

    def update(self, **fields):
        self.updates.append(fields)
        if "output" in fields:
            self.output = fields["output"]


class FakeClient:
    def __init__(self):
        self.observations = []
        self.active_session_id = None
        self.flush_count = 0
        self.flush_error = None
        self.finalize_error = None

    @contextmanager
    def start_as_current_observation(self, *, name, input=None, output=None, **_kwargs):
        observation = FakeObservation(name, input, output, self.active_session_id)
        self.observations.append(observation)
        try:
            yield observation
        finally:
            if name == "jarvis.turn" and self.finalize_error:
                raise self.finalize_error

    @contextmanager
    def propagate_attributes(self, *, session_id):
        previous = self.active_session_id
        self.active_session_id = session_id
        try:
            yield
        finally:
            self.active_session_id = previous

    def flush(self):
        self.flush_count += 1
        if self.flush_error:
            raise self.flush_error


class TurnTraceTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeClient()
        self.handler = object()
        self.session_id = uuid4()
        self.llm = MagicMock()
        self.llm.invoke.return_value = AIMessage(
            content="  Resposta curta.  ",
            additional_kwargs={"reasoning_content": "  pensei nisso  "},
        )
        previous_llm = brain._llm
        previous_instructions = brain._instructions
        brain._llm = self.llm
        brain._instructions = "Responda em {language_name}."
        self.addCleanup(setattr, brain, "_llm", previous_llm)
        self.addCleanup(setattr, brain, "_instructions", previous_instructions)

        self.enterContext(patch.object(observability, "_client", self.client))
        self.enterContext(
            patch.object(
                observability,
                "propagate_attributes",
                self.client.propagate_attributes,
            )
        )
        self.enterContext(
            patch.object(observability, "CallbackHandler", return_value=self.handler)
        )
        self.resolve = self.enterContext(
            patch.object(brain, "resolve_session", return_value=self.session_id)
        )
        self.append = self.enterContext(patch.object(brain, "append_message"))
        self.enterContext(
            patch.object(brain, "load_window", return_value=[("user", "pedido cru")])
        )

    def test_turn_records_session_input_generation_decision_and_spoken_output(self):
        reply = brain.generate_reply("pedido cru", "pt")

        self.assertEqual(reply.spoken, "Resposta curta.")
        self.assertEqual(reply.reasoning, "pensei nisso")
        self.assertEqual(len(self.client.observations), 2)
        root, decision = self.client.observations
        self.assertEqual(root.name, "jarvis.turn")
        self.assertEqual(root.session_id, str(self.session_id))
        self.assertEqual(root.input, "pedido cru")
        self.assertEqual(root.output, reply.spoken)
        self.assertEqual(decision.name, "decisao")
        self.assertEqual(
            decision.output,
            {
                "pensamento": "pensei nisso",
                "tools_oferecidas": [],
                "tool_calls": [],
                "considerou_tools": False,
                "falado": reply.spoken,
            },
        )
        self.assertEqual(decision.session_id, str(self.session_id))
        self.assertEqual(self.client.flush_count, 1)
        config = self.llm.invoke.call_args.kwargs["config"]
        self.assertEqual(config["callbacks"], [self.handler])

    def test_two_postgres_sessions_produce_separate_trace_sessions(self):
        second_session_id = uuid4()
        self.resolve.side_effect = [self.session_id, second_session_id]

        brain.generate_reply("primeiro", "pt")
        brain.generate_reply("segundo", "pt")

        roots = [obs for obs in self.client.observations if obs.name == "jarvis.turn"]
        self.assertEqual(len(roots), 2)
        self.assertEqual(
            [root.session_id for root in roots],
            [str(self.session_id), str(second_session_id)],
        )
        self.assertEqual(self.client.flush_count, 2)

    def test_emitted_tool_call_sets_decision_flag_without_offering_tools(self):
        self.llm.invoke.return_value = AIMessage(
            content="Feito.",
            tool_calls=[{"name": "buscar", "args": {"termo": "tempo"}, "id": "call-1"}],
        )

        brain.generate_reply("pedido cru", "pt")

        decision = self.client.observations[1]
        self.assertEqual(decision.output["pensamento"], None)
        self.assertEqual(decision.output["tools_oferecidas"], [])
        self.assertEqual(
            decision.output["tool_calls"],
            [{"name": "buscar", "args": {"termo": "tempo"}}],
        )
        self.assertTrue(decision.output["considerou_tools"])

    def test_invoke_error_marks_trace_flushes_and_propagates(self):
        self.llm.invoke.side_effect = RuntimeError("Groq falhou")

        with self.assertRaisesRegex(RuntimeError, "Groq falhou"):
            brain.generate_reply("pedido cru", "pt")

        root = self.client.observations[0]
        self.assertEqual(root.name, "jarvis.turn")
        self.assertIn(
            {"level": "ERROR", "status_message": "Groq falhou"}, root.updates
        )
        self.assertEqual(self.client.flush_count, 1)
        self.append.assert_called_once_with(self.session_id, "user", "pedido cru", "pt")

    def test_flush_error_prints_and_preserves_reply(self):
        self.client.flush_error = RuntimeError("envio falhou")

        with patch("builtins.print") as printed:
            reply = brain.generate_reply("pedido cru", "pt")

        self.assertEqual(reply.spoken, "Resposta curta.")
        self.assertEqual(self.client.flush_count, 1)
        printed.assert_called_once()
        self.assertIn("envio falhou", printed.call_args.args[0])

    def test_root_finalization_error_prints_and_preserves_reply(self):
        self.client.finalize_error = RuntimeError("finalização falhou")

        with patch("builtins.print") as printed:
            reply = brain.generate_reply("pedido cru", "pt")

        self.assertEqual(reply.spoken, "Resposta curta.")
        self.assertEqual(self.client.flush_count, 1)
        self.assertEqual(self.client.observations[0].output, reply.spoken)
        printed.assert_called_once()
        self.assertIn("finalização falhou", printed.call_args.args[0])

    def test_invoke_error_survives_root_finalization_error(self):
        groq_error = RuntimeError("Groq falhou")
        self.llm.invoke.side_effect = groq_error
        self.client.finalize_error = RuntimeError("finalização falhou")

        with patch("builtins.print") as printed:
            with self.assertRaises(RuntimeError) as raised:
                brain.generate_reply("pedido cru", "pt")

        self.assertIs(raised.exception, groq_error)
        self.assertEqual(self.client.flush_count, 1)
        self.assertIn(
            {"level": "ERROR", "status_message": "Groq falhou"},
            self.client.observations[0].updates,
        )
        self.assertTrue(any("finalização falhou" in call.args[0] for call in printed.call_args_list))


class PingLangfuseTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings(
            token="gsk_test",
            model="openai/gpt-oss-20b",
            postgres_user="jarvis",
            postgres_password="jarvis",
            postgres_db="jarvis",
            langfuse_public_key="pk-lf-test",
            langfuse_secret_key="sk-lf-test",
            langfuse_base_url="http://127.0.0.1:3000",
            langfuse_init_project_public_key="pk-lf-test",
            langfuse_init_project_secret_key="sk-lf-test",
            encryption_key="0123456789abcdef" * 4,
        )

    def test_ping_checks_ready_and_authenticated_project(self):
        ready = MagicMock()
        ready.getcode.return_value = 200
        project = MagicMock()
        project.getcode.return_value = 200
        project.read.return_value = json.dumps({"data": [{"id": "project-1"}]}).encode()
        first = MagicMock()
        first.__enter__.return_value = ready
        second = MagicMock()
        second.__enter__.return_value = project

        with patch.object(observability, "urlopen", side_effect=[first, second]) as opened:
            observability.ping_langfuse(self.settings)

        self.assertEqual(opened.call_count, 2)
        ready_request = opened.call_args_list[0].args[0]
        projects_request = opened.call_args_list[1].args[0]
        self.assertEqual(ready_request.full_url, "http://127.0.0.1:3000/api/public/ready")
        self.assertEqual(projects_request.full_url, "http://127.0.0.1:3000/api/public/projects")
        self.assertEqual(ready_request.get_method(), "GET")
        self.assertEqual(projects_request.get_method(), "GET")
        self.assertTrue(projects_request.get_header("Authorization").startswith("Basic "))
        self.assertEqual([call.kwargs["timeout"] for call in opened.call_args_list], [5, 5])

    def test_ping_sanitizes_refused_key_and_unreachable_service(self):
        for failure in (
            HTTPError(
                url="http://127.0.0.1:3000/api/public/projects",
                code=401,
                msg="secret sk-lf-test refused",
                hdrs=None,
                fp=None,
            ),
            URLError("secret sk-lf-test not reachable"),
        ):
            with self.subTest(failure=type(failure).__name__):
                with patch.object(observability, "urlopen", side_effect=failure):
                    with self.assertRaises(RuntimeError) as ctx:
                        observability.ping_langfuse(self.settings)
                self.assertEqual(str(ctx.exception), "Langfuse inacessível")
                self.assertNotIn("sk-lf-test", str(ctx.exception))

    def test_init_brain_aborts_before_llm_when_langfuse_is_unreachable(self):
        previous_llm = brain._llm
        previous_settings = brain._settings
        previous_instructions = brain._instructions
        self.addCleanup(setattr, brain, "_llm", previous_llm)
        self.addCleanup(setattr, brain, "_settings", previous_settings)
        self.addCleanup(setattr, brain, "_instructions", previous_instructions)
        brain._llm = None

        with patch.object(brain, "load_settings", return_value=self.settings), patch.object(
            brain, "assert_schema_up_to_date"
        ), patch.object(brain, "init_observability"), patch.object(
            brain, "ping_langfuse", side_effect=RuntimeError("Langfuse inacessível")
        ), patch.object(brain, "ChatGroq") as chat_groq:
            with self.assertRaisesRegex(RuntimeError, "Langfuse inacessível"):
                brain.init_brain()

        chat_groq.assert_not_called()

