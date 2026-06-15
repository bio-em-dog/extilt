from pydantic import BaseModel


class FolderInfo(BaseModel):
    name: str
    source_path: str
    source_type: str
    image_count: int
    order_index: int = 0


class ImageInfo(BaseModel):
    name: str
    path: str
    is_mrc: bool


class MarkedImages(BaseModel):
    reviewer: str = ""
    folder_name: str
    filenames: list[str]


class MarkedImagesResponse(BaseModel):
    reviewer: str
    folder_name: str
    filenames: list[str]


