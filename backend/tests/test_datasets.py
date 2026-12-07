"""Datasets API (phase 6): CRUD, items, the mflux export layout and the storage rules
(dataset assets survive maintenance; deleting a dataset leaves nothing behind)."""

from typing import Any, cast

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_settings
from tests.images import image_bytes


def app_state(client: TestClient) -> FastAPI:
    """The app behind the TestClient (`TestClient.app` is typed as a plain ASGI app)."""
    return cast(FastAPI, client.app)


def create_dataset(
    client: TestClient, mode: str = "txt2img", name: str = "Mi dataset"
) -> dict[str, Any]:
    response = client.post("/api/v1/datasets", json={"name": name, "mode": mode})
    assert response.status_code == 201, response.text
    return cast(dict[str, Any], response.json())


def add_item(
    client: TestClient,
    dataset: dict[str, Any],
    *,
    target: bytes | None = None,
    context: bytes | None = None,
    caption: str = "un caption",
) -> Any:
    data: dict[str, Any] = {"caption": caption}
    files: dict[str, Any] = {"image": ("objetivo.png", target or image_bytes(), "image/png")}
    if context is not None:
        files["context"] = ("contexto.png", context, "image/png")
    return client.post(f"/api/v1/datasets/{dataset['id']}/items", data=data, files=files)


def storage_usage(client: TestClient) -> dict[str, int]:
    response = client.get("/api/v1/maintenance/storage")
    assert response.status_code == 200
    return cast(dict[str, int], response.json())


# --------------------------------------------------------------------- datasets


def test_create_read_and_list_datasets(client: TestClient) -> None:
    dataset = create_dataset(client, mode="edit", name="Estilos")
    assert dataset["name"] == "Estilos"
    assert dataset["mode"] == "edit"
    assert dataset["item_count"] == 0

    read = client.get(f"/api/v1/datasets/{dataset['id']}")
    assert read.status_code == 200
    assert read.json() == dataset

    listing = client.get("/api/v1/datasets")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["id"] == dataset["id"]


def test_create_dataset_validations(client: TestClient) -> None:
    assert client.post("/api/v1/datasets", json={"name": "", "mode": "txt2img"}).status_code == 422
    assert client.post("/api/v1/datasets", json={"name": "x", "mode": "other"}).status_code == 422
    assert (
        client.post("/api/v1/datasets", json={"name": "x" * 81, "mode": "txt2img"}).status_code
        == 422
    )


def test_unknown_dataset_is_404(client: TestClient) -> None:
    assert client.get("/api/v1/datasets/nope").status_code == 404
    assert client.delete("/api/v1/datasets/nope").status_code == 404
    assert client.get("/api/v1/datasets/nope/items").status_code == 404


def test_datasets_are_sorted_newest_first(client: TestClient) -> None:
    first = create_dataset(client, name="Primero")
    second = create_dataset(client, name="Segundo")
    listing = client.get("/api/v1/datasets").json()
    assert [item["id"] for item in listing["items"]] == [second["id"], first["id"]]


# ------------------------------------------------------------------------ items


def test_add_txt2img_item(client: TestClient) -> None:
    dataset = create_dataset(client)
    response = add_item(client, dataset, caption="un gato azul")
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["caption"] == "un gato azul"
    assert item["position"] == 1
    assert item["context"] is None
    assert item["context_thumbnail"] is None
    assert item["target"]["width"] == 320
    assert item["target_thumbnail"]["id"] != item["target"]["id"]

    read = client.get(f"/api/v1/datasets/{dataset['id']}")
    assert read.json()["item_count"] == 1


def test_add_edit_item_needs_and_accepts_context(client: TestClient) -> None:
    dataset = create_dataset(client, mode="edit")
    assert add_item(client, dataset).status_code == 422

    response = add_item(client, dataset, context=image_bytes())
    assert response.status_code == 201, response.text
    item = response.json()
    assert item["context"] is not None
    assert item["context_thumbnail"] is not None
    assert item["position"] == 1


def test_txt2img_rejects_context(client: TestClient) -> None:
    dataset = create_dataset(client)
    response = add_item(client, dataset, context=image_bytes())
    assert response.status_code == 422
    assert response.json()["error"]["kind"] == "invalid_input"


def test_positions_are_consecutive(client: TestClient) -> None:
    dataset = create_dataset(client)
    first = add_item(client, dataset, caption="uno").json()
    second = add_item(client, dataset, caption="dos").json()
    assert [first["position"], second["position"]] == [1, 2]

    page = client.get(f"/api/v1/datasets/{dataset['id']}/items").json()
    assert page["total"] == 2
    assert [item["id"] for item in page["items"]] == [first["id"], second["id"]]


def test_add_item_rejects_oversized_images(tmp_path: Any) -> None:
    settings = make_settings(tmp_path / "storage", max_upload_bytes=100)
    with TestClient(create_app(settings)) as client:
        dataset = create_dataset(client)
        assert add_item(client, dataset, target=b"x" * 101).status_code == 413

        edit = create_dataset(client, mode="edit")
        assert add_item(client, edit, context=b"x" * 101).status_code == 413


def test_failed_item_leaves_no_files_behind(client: TestClient) -> None:
    dataset = create_dataset(client)
    assert add_item(client, dataset, target=b"no es una imagen").status_code == 422
    usage = storage_usage(client)
    assert usage["orphan_files"] == 0
    assert usage["unreferenced_assets"] == 0


def test_delete_item_removes_files(client: TestClient) -> None:
    dataset = create_dataset(client, mode="edit")
    item = add_item(client, dataset, context=image_bytes()).json()
    response = client.delete(f"/api/v1/datasets/{dataset['id']}/items/{item['id']}")
    assert response.status_code == 200
    assert response.json()["deleted"] == 1
    assert client.get(f"/api/v1/datasets/{dataset['id']}/items").json()["total"] == 0

    usage = storage_usage(client)
    assert usage["orphan_files"] == 0
    assert usage["unreferenced_assets"] == 0


def test_delete_unknown_item_is_404(client: TestClient) -> None:
    dataset = create_dataset(client)
    assert client.delete(f"/api/v1/datasets/{dataset['id']}/items/nope").status_code == 404


# -------------------------------------------------- storage rules and deletion


def test_dataset_assets_survive_cleanup(client: TestClient) -> None:
    dataset = create_dataset(client)
    add_item(client, dataset, context=image_bytes())
    response = client.post("/api/v1/maintenance/cleanup")
    assert response.status_code == 200
    assert response.json()["deleted_assets"] == 0

    usage = storage_usage(client)
    assert usage["unreferenced_assets"] == 0


def test_delete_dataset_removes_everything(client: TestClient) -> None:
    dataset = create_dataset(client, mode="edit")
    add_item(client, dataset, context=image_bytes())
    client.post(f"/api/v1/datasets/{dataset['id']}/export")

    files = app_state(client).state.files
    export_dir = files.root / "dataset_exports" / dataset["id"]
    assert export_dir.exists()

    response = client.delete(f"/api/v1/datasets/{dataset['id']}")
    assert response.status_code == 200
    assert client.get(f"/api/v1/datasets/{dataset['id']}").status_code == 404
    assert not export_dir.exists()

    usage = storage_usage(client)
    assert usage["orphan_files"] == 0
    assert usage["unreferenced_assets"] == 0


def test_delete_dataset_refused_while_training_runs_exist(client: TestClient) -> None:
    dataset = create_dataset(client)
    with app_state(client).state.db.connect() as c:
        c.execute(
            """INSERT INTO training_runs (id, dataset_id, mode, base_model, base_revision,
                                          config_json, created_at, updated_at)
               VALUES ('run1', ?, 'txt2img', 'base', 'rev', '{}',
                       '2026-12-06T00:00:00+00:00', '2026-12-06T00:00:00+00:00')""",
            (dataset["id"],),
        )
    response = client.delete(f"/api/v1/datasets/{dataset['id']}")
    assert response.status_code == 409
    assert response.json()["error"]["kind"] == "conflict"
    assert client.get(f"/api/v1/datasets/{dataset['id']}").status_code == 200


# ----------------------------------------------------------------------- export


def test_export_txt2img_layout(client: TestClient) -> None:
    dataset = create_dataset(client)
    add_item(client, dataset, caption="primer caption")
    add_item(client, dataset, caption="segundo caption")

    response = client.post(f"/api/v1/datasets/{dataset['id']}/export")
    assert response.status_code == 200
    assert response.json() == {"dataset_id": dataset["id"], "mode": "txt2img", "items": 2}

    files = app_state(client).state.files
    export = files.root / "dataset_exports" / dataset["id"]
    assert sorted(path.name for path in export.iterdir()) == [
        "001.png",
        "001.txt",
        "002.png",
        "002.txt",
    ]
    assert (export / "001.txt").read_text(encoding="utf-8") == "primer caption"
    assert (export / "002.txt").read_text(encoding="utf-8") == "segundo caption"


def test_export_edit_layout(client: TestClient) -> None:
    dataset = create_dataset(client, mode="edit")
    add_item(client, dataset, context=image_bytes(), caption="hazlo de noche")

    response = client.post(f"/api/v1/datasets/{dataset['id']}/export")
    assert response.status_code == 200
    assert response.json() == {"dataset_id": dataset["id"], "mode": "edit", "items": 1}

    files = app_state(client).state.files
    export = files.root / "dataset_exports" / dataset["id"]
    assert sorted(path.name for path in export.iterdir()) == [
        "001_in.png",
        "001_in.txt",
        "001_out.png",
    ]
    assert (export / "001_in.txt").read_text(encoding="utf-8") == "hazlo de noche"


def test_export_rebuilds_from_scratch(client: TestClient) -> None:
    dataset = create_dataset(client)
    item = add_item(client, dataset, caption="uno").json()
    client.post(f"/api/v1/datasets/{dataset['id']}/export")

    client.delete(f"/api/v1/datasets/{dataset['id']}/items/{item['id']}")
    # Now empty: the export fails with 422 and the derived directory is gone.
    assert client.post(f"/api/v1/datasets/{dataset['id']}/export").status_code == 422

    files = app_state(client).state.files
    export = files.root / "dataset_exports" / dataset["id"]
    assert not export.exists()


def test_export_empty_dataset_is_422(client: TestClient) -> None:
    dataset = create_dataset(client)
    assert client.post(f"/api/v1/datasets/{dataset['id']}/export").status_code == 422


def test_export_unknown_dataset_is_404(client: TestClient) -> None:
    assert client.post("/api/v1/datasets/nope/export").status_code == 404
