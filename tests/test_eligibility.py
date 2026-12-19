import asyncio

from telethon.tl.types import User

from spamfilter.heuristics import load_config
from spamfilter.main import judge


class FakeList(list):
    total = 0


class FakeClient:
    def __init__(self, i_wrote=False, total=1):
        self.i_wrote, self.total = i_wrote, total

    async def _iter(self):
        if self.i_wrote:
            yield object()

    def iter_messages(self, user, from_user=None, limit=None):
        assert from_user == "me"
        return self._iter()

    async def get_messages(self, user, limit=1):
        l = FakeList([object()])
        l.total = self.total
        return l


def user(**kw):
    base = dict(id=12345, first_name="Qx7vTr", last_name="Pz9Kw", username=None, photo=None)
    base.update(kw)
    return User(**base)


TEXT = "✨ Howdy, happy to see you!"
CFG = load_config()


def run(client, u):
    return asyncio.run(judge(client, u, TEXT, CFG))


def test_stranger_spam_is_flagged():
    v, _ = run(FakeClient(), user())
    assert v and v.is_spam


def test_contact_never_touched():
    assert run(FakeClient(), user(contact=True))[0] is None
    assert run(FakeClient(), user(mutual_contact=True))[0] is None


def test_bot_and_self_never_touched():
    assert run(FakeClient(), user(bot=True))[0] is None
    assert run(FakeClient(), user(is_self=True))[0] is None


def test_chat_where_i_wrote_never_touched():
    v, why = run(FakeClient(i_wrote=True), user())
    assert v is None and "written" in why


def test_long_chat_skipped():
    assert run(FakeClient(total=50), user())[0] is None
