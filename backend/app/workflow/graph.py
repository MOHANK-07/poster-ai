from collections.abc import Callable
from io import BytesIO
from typing import TypedDict

from fastapi import UploadFile
from langgraph.graph import END, START, StateGraph
from starlette.datastructures import Headers

from app.business.storage import Storage, sanitized
from app.core.config import GenerationSettings as Settings
from app.core.errors import Problem
from app.images import composition
from app.images.provider import Artwork
from app.images.provider import Failure as ImageFailure

from . import prompts, providers
from .providers import Failure


class State(TypedDict, total=False):
    brief: dict
    reference_id: int | None
    visual_notes: str | None
    direction: str
    image_key: str
    png: bytes


class Nodes:
    def __init__(
        self,
        settings: Settings,
        store: Storage | None,
        thread_id: str,
        art: Artwork,
        publish: Callable[[bytes], str] | None,
        reference_key: str | None,
        logo_key: str | None,
        progress: Callable[[str], None],
    ):
        self.settings = settings
        self.store = store
        self.thread_id = thread_id
        self.art = art
        self.publish = publish
        self.reference_key = reference_key
        self.logo_key = logo_key
        # Keep validated pixels local to this invocation, outside checkpoints.
        self.reference: bytes | None = None
        self.logo: bytes | None = None
        self.progress = progress

    def asset(self, key: str, kind: str) -> bytes:
        assert self.store is not None
        try:
            file = UploadFile(
                BytesIO(self.store.read(key)),
                filename=kind + ".png",
                headers=Headers({"content-type": "image/png"}),
            )
            image = sanitized(file, self.settings.asset_max_bytes)
            if len(image) > self.settings.asset_max_bytes:
                raise Failure(kind)
            return image
        except Problem as exc:
            raise Failure("storage" if exc.code == "storage" else kind) from None

    def reference_condition(self, state: State) -> dict:
        if self.store is None:
            # Public requests supply validated pixels directly, without lookup keys.
            return {"visual_notes": None}
        if state["reference_id"] is not None:
            if not self.reference_key:
                raise Failure("reference")
            self.reference = self.asset(self.reference_key, "reference")
        if state["brief"]["reserve_logo_space"]:
            if not self.logo_key:
                raise Failure("logo")
            self.logo = self.asset(self.logo_key, "logo")
        return {"visual_notes": None}

    def vision(self, state: State) -> dict:
        self.progress("vision")
        if not self.reference:
            raise Failure("reference")
        notes = providers.complete(
            self.settings,
            prompts.VISION,
            {"task": "Describe the attached design."},
            image=self.reference,
            thread_id=self.thread_id,
        )
        return {"visual_notes": notes}

    def engineer(self, state: State) -> dict:
        self.progress("prompt")
        inputs = {"brief": state["brief"]}
        if state.get("visual_notes"):
            inputs["visual_notes"] = state["visual_notes"]
        direction = providers.complete(
            self.settings,
            prompts.ENGINEER,
            inputs,
            thread_id=self.thread_id,
        )
        return {"direction": direction}

    def generate(self, state: State) -> dict:
        brief = state["brief"]
        prompt = prompts.IMAGE.format(
            direction=state["direction"],
            format=brief["format"],
            width=brief["width"],
            height=brief["height"],
            ratio=brief["ratio"],
            orientation=brief["orientation"],
            logo="Leave the upper-left quarter clear for the supplied logo."
            if self.logo
            else "",
        ).strip()
        reference = None
        if self.reference and self.art.supports_reference:
            reference = composition.prepare_reference(self.reference)
        self.progress("image")
        size = (brief["width"], brief["height"])
        raw = self.art.generate(prompt, size, reference)
        self.progress("render")
        try:
            png = composition.compose(raw, size, self.logo)
        except (OSError, ValueError, OverflowError, MemoryError):
            raise ImageFailure("render") from None
        if self.publish is None:
            return {"png": png}
        self.progress("storage")
        return {"image_key": self.publish(png)}


def build(nodes: Nodes, saver):
    graph = StateGraph(State)
    graph.add_node("reference", nodes.reference_condition)
    graph.add_node("vision", nodes.vision)
    graph.add_node("prompt", nodes.engineer)
    graph.add_node("image", nodes.generate)
    graph.add_edge(START, "reference")
    graph.add_conditional_edges(
        "reference",
        lambda state: nodes.reference is not None,
        {True: "vision", False: "prompt"},
    )
    graph.add_edge("vision", "prompt")
    graph.add_edge("prompt", "image")
    graph.add_edge("image", END)
    return graph.compile(checkpointer=saver)
