from typing import Annotated

from pydantic import BaseModel, StrictBool, StringConstraints


class ItemInput(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    description: str | None = None
    completed: StrictBool = False


class Item(ItemInput):
    id: int
