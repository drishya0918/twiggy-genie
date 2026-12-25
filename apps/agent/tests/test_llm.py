from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, Mock

import httpx
import pytest
from openai import BadRequestError
from pydantic import BaseModel

from genie.llm import ModelUnavailableError, OpenAICompatible


class Form(BaseModel):
    kind: str


def _model(*answers: str) -> tuple[OpenAICompatible, AsyncMock]:
    def reply(text: str) -> Any:
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))], usage=None
        )

    create = AsyncMock(side_effect=[reply(a) for a in answers])
    client = Mock()
    client.chat.completions.create = create
    return OpenAICompatible(client=client, model="m"), create


async def test_a_cut_off_answer_is_asked_for_once_more() -> None:
    model, create = _model('{"kind": "ord', '{"kind": "order"}')
    assert await model.parse("parse", [], Form) == {"kind": "order"}
    assert create.await_count == 2


async def test_a_host_that_refuses_the_answer_is_asked_once_more() -> None:
    model, create = _model('{"kind": "order"}')
    refused = httpx.Response(400, request=httpx.Request("POST", "https://llm.example"))
    good = create.side_effect
    create.side_effect = [BadRequestError("schema", response=refused, body=None), *good]
    assert await model.parse("parse", [], Form) == {"kind": "order"}


@pytest.mark.parametrize("bad", ["", "[]", "sorry"])
async def test_two_bad_answers_are_an_outage(bad: str) -> None:
    model, create = _model(bad, bad)
    with pytest.raises(ModelUnavailableError):
        await model.parse("parse", [], Form)
    assert create.await_count == 2


@pytest.mark.parametrize(
    ("url", "models"),
    [("https://openrouter.ai/api/v1/", ["m", "spare"]), ("https://llm.example/v1/", None)],
)
async def test_the_backup_is_offered_only_where_it_is_understood(
    url: str, models: list[str] | None
) -> None:
    _, create = _model('{"kind": "order"}')
    client = Mock(base_url=url)
    client.chat.completions.create = create
    await OpenAICompatible(client=client, model="m", backup="spare").parse("parse", [], Form)
    assert create.await_args is not None
    extra = create.await_args.kwargs["extra_body"]
    assert extra.get("models") == models
    assert ("provider" in extra) == (models is not None)
