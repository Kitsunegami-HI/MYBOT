"""No genuine media, model access or JM network traffic."""
import asyncio
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from core.personas import PersonaStore
from plugins import jm_reader as jm


def note(n, decision="continue", verdict="like"):
    return jm.parse_note(json.dumps(dict(adults_confirmed=True, observation=f"第{n}格的雨伞在门边",
                             opinion="喜欢把线索藏在角落", verdict=verdict, decision=decision)))


class ReaderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = PersonaStore(Path(temp.name)/"reader.db")
        self.key = jm.install_persona(self.store)
        self.owner = self.store.resolve(self.key)
        self.other = self.store.save("测试", "理性", [], False)
        self.source = Mock()
        self.source.find.return_value = ("337", ["first", "second"])
        self.source.open.return_value = ["first", "second"]
        self.source.page.return_value = b"only a stub"
        self.vision = SimpleNamespace(read=AsyncMock(side_effect=[note(1),note(2)]),check=AsyncMock())

    async def test_pause_resume_record_only_on_completion(self):
        job = jm.Reading(self.store,self.owner,self.vision,1)
        await job.browse(self.source)
        self.assertEqual(self.store.diary(),[])
        self.assertIn("雨伞",self.store.context(self.owner,"看了什么"))
        self.assertNotIn("雨伞", self.store.context(self.store.resolve(self.other),"绯音看了什么"))
        job = jm.Reading(self.store,self.owner,self.vision,1)
        await job.browse(self.source)
        self.source.open.assert_called_once_with("337")
        self.assertEqual(self.source.page.call_args.args[1],2)
        self.assertEqual(self.store.growth(self.key),{"adult":5})
        self.assertEqual(self.store.shared(self.other)[0]["kind"],"private")
        with self.assertRaises(ValueError):
            self.store.remember_page(self.owner,"337",2,2,"夫妻",note(2))
        self.store.undo(self.key,self.store.diary()[0]["id"])
        self.assertEqual(self.store.reading_state(self.key)["notes"],[])

    async def test_switch_and_stop_and_preferences(self):
        self.vision.read.side_effect=[note(1,"switch","dislike"),note(2,"stop","neutral")]
        self.source.find.side_effect=[("3",["a","b"]),("4",["c"])]
        job=jm.Reading(self.store,self.owner,self.vision,9)
        await job.browse(self.source)
        self.assertEqual(job.count,2)
        self.assertEqual(self.store.growth(self.key),{})
        state=self.store.reading_state(self.key)
        self.assertNotIn(state["books"]["3"]["topic"],jm.interests(state["scores"]))
        self.assertEqual(len(self.store.diary()),1)
        self.store.record(self.key,"books",1)
        self.store.forget_reading(self.key)
        self.assertEqual(self.store.growth(self.key),{"books":5})
        self.assertEqual(self.store.reading_state(self.key)["scores"],{})

    async def test_vision_failure_cancellation_and_revoke(self):
        vision = SimpleNamespace(check=AsyncMock(side_effect=jm.ReaderError("失败")))
        with patch.object(jm,"JMSource") as source:
            await jm.Reading(self.store,self.owner,vision,1).run()
            source.assert_not_called()
        waiting=asyncio.Event()
        async def pending(*args):
            waiting.set()
            await asyncio.sleep(10)
        self.vision.read.side_effect=pending
        with patch.object(jm,"JMSource",return_value=self.source):
            job=jm.Reading(self.store,self.owner,self.vision,1)
            task=asyncio.create_task(job.run())
            await asyncio.wait_for(waiting.wait(),3)
            task.cancel()
            await task
        async def revoke(*args):
            self.store.save(self.owner.name,self.owner.style,[],True,self.key)
            return note(1)
        self.vision.read.side_effect=revoke
        with self.assertRaises(jm.ReaderError):
            await jm.Reading(self.store,self.owner,self.vision,1).browse(self.source)
        self.assertEqual(self.store.reading_state(self.key)["notes"],[])

    def test_preflight_and_explicit_age(self):
        for bad in ('{}', 'null', 'no', '{"adults_confirmed":false}', '{"adults_confirmed":1}'):
            with self.assertRaises(jm.ReaderError):
                jm.parse_note(bad)
        source=jm.JMSource.__new__(jm.JMSource)
        source.client=Mock()
        source.client.get_album_detail.return_value=SimpleNamespace(name="年龄不明")
        self.assertIsNone(source.open("1"))
        self.assertTrue(jm.ADULT.search("本作中所有角色均已成年"))
        source.client.get_album_detail.return_value=SimpleNamespace(name="全体人物皆为成年人 17岁")
        self.assertIsNone(source.open("2"))
        source.client.get_photo_detail.assert_not_called()

    async def test_cloud_consent_and_image_body(self):
        url="https://model.example/v1"
        for host in ("","other.example"):
            with self.assertRaises(jm.ReaderError):
                jm.Vision("vision",cloud=True,base=url,key="test",confirmation=host)
        with self.assertRaises(jm.ReaderError):
            jm.Vision("vision",cloud=True,base="http://model.example",key="test",confirmation="model.example")
        model=jm.Vision("vision",cloud=True,base=url,key="test",confirmation="model.example")
        response=Mock()
        response.json.return_value={"choices":[{"message":{"content":note(7).model_dump_json()}}]}
        with patch("httpx.AsyncClient.post",new=AsyncMock(return_value=response)) as post:
            result=await model.read(b"example",self.owner,{"scores":{},"last":""})
            self.assertEqual(result,note(7))
            body=post.await_args.kwargs["json"]
            self.assertIn("data:image/jpeg;base64,",str(body))
            self.assertNotIn(self.owner.style,str(body))
            self.assertNotIn(self.owner.name,str(body))
            self.assertNotIn("tools",body)

    async def test_reader_api_checks_before_search(self):
        import httpx
        with patch.dict(os.environ,{"MYBOT_ADMIN_TOKEN":"offline-test-only"}):
            from core import web_server as w
            from core.auth import get_admin_token
        with patch.object(w,"persona_store",self.store),patch.object(w,"_reader_plugin",return_value=jm), \
                patch.object(w,"_reader_service",return_value=("https://model.example/v1","test","vision")), \
                patch.object(jm,"JMSource") as source:
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=w.app),base_url="http://testserver/api/personas/") as client:
                p=self.key+"/jm"
                self.assertEqual((await client.get(p)).status_code,401)
                client.headers["X-MyBot-Token"]=get_admin_token()
                self.assertEqual((await client.get(self.other+"/jm")).status_code,403)
                self.assertEqual((await client.get(p)).json()["pages"],0)
                data=dict(cloud=True,model="vision",limit=3,authorized=False)
                self.assertEqual((await client.post(p,json=data)).status_code,403)
                data["authorized"]=True
                self.assertEqual((await client.post(p,json=data)).status_code,409)
                self.assertEqual((await client.post(p,json=dict(data,limit=61))).status_code,422)
                source.assert_not_called()
