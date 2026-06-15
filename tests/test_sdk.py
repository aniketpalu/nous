"""Tests for nous.sdk — Cursor SDK integration."""

import os
from unittest.mock import patch, MagicMock

import pytest

from nous.sdk import sdk_ready, start_agent, resume_agent


class TestSdkReady:
    def test_ready_when_sdk_and_key(self):
        with patch("nous.sdk.SDK_AVAILABLE", True):
            with patch.dict(os.environ, {"CURSOR_API_KEY": "cursor_test"}):
                assert sdk_ready() is True

    def test_not_ready_without_key(self):
        with patch("nous.sdk.SDK_AVAILABLE", True):
            env = os.environ.copy()
            env.pop("CURSOR_API_KEY", None)
            with patch.dict(os.environ, env, clear=True):
                assert sdk_ready() is False

    def test_not_ready_without_sdk(self):
        with patch("nous.sdk.SDK_AVAILABLE", False):
            with patch.dict(os.environ, {"CURSOR_API_KEY": "cursor_test"}):
                assert sdk_ready() is False


class TestStartAgent:
    def test_returns_none_without_sdk(self):
        with patch("nous.sdk.SDK_AVAILABLE", False):
            assert start_agent("prompt", "/tmp") is None

    def test_returns_none_without_key(self):
        with patch("nous.sdk.SDK_AVAILABLE", True):
            env = os.environ.copy()
            env.pop("CURSOR_API_KEY", None)
            with patch.dict(os.environ, env, clear=True):
                assert start_agent("prompt", "/tmp") is None

    @patch("nous.sdk.Agent")
    def test_creates_agent_and_streams(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.agent_id = "agent-123"
        mock_agent.__enter__ = MagicMock(return_value=mock_agent)
        mock_agent.__exit__ = MagicMock(return_value=False)
        mock_agent_cls.create.return_value = mock_agent

        mock_block = MagicMock()
        mock_block.type = "text"
        mock_block.text = "hello"

        mock_msg = MagicMock()
        mock_msg.type = "assistant"
        mock_msg.message.content = [mock_block]

        mock_run = MagicMock()
        mock_run.messages.return_value = [mock_msg]
        mock_result = MagicMock()
        mock_result.status = "finished"
        mock_run.wait.return_value = mock_result
        mock_agent.send.return_value = mock_run

        with patch("nous.sdk.SDK_AVAILABLE", True):
            with patch.dict(os.environ, {"CURSOR_API_KEY": "cursor_test"}):
                result = start_agent("do stuff", "/tmp")

        assert result == "agent-123"
        mock_agent.send.assert_called_once_with("do stuff")


class TestResumeAgent:
    def test_returns_false_without_sdk(self):
        with patch("nous.sdk.SDK_AVAILABLE", False):
            assert resume_agent("agent-123", "prompt") is False

    def test_returns_false_without_key(self):
        with patch("nous.sdk.SDK_AVAILABLE", True):
            env = os.environ.copy()
            env.pop("CURSOR_API_KEY", None)
            with patch.dict(os.environ, env, clear=True):
                assert resume_agent("agent-123", "prompt") is False

    @patch("nous.sdk.Agent")
    def test_resumes_and_streams(self, mock_agent_cls):
        mock_agent = MagicMock()
        mock_agent.__enter__ = MagicMock(return_value=mock_agent)
        mock_agent.__exit__ = MagicMock(return_value=False)
        mock_agent_cls.resume.return_value = mock_agent

        mock_block = MagicMock()
        mock_block.type = "text"
        mock_block.text = "continued"

        mock_msg = MagicMock()
        mock_msg.type = "assistant"
        mock_msg.message.content = [mock_block]

        mock_run = MagicMock()
        mock_run.messages.return_value = [mock_msg]
        mock_result = MagicMock()
        mock_result.status = "finished"
        mock_run.wait.return_value = mock_result
        mock_agent.send.return_value = mock_run

        with patch("nous.sdk.SDK_AVAILABLE", True):
            with patch.dict(os.environ, {"CURSOR_API_KEY": "cursor_test"}):
                result = resume_agent("agent-123", "continue work")

        assert result is True
        mock_agent_cls.resume.assert_called_once()
