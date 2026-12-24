"""Optional Streamlit management client; all data operations use MemoryService."""

import json
import os
import tempfile
from argparse import Namespace
from pathlib import Path

import streamlit as st

from mnemora import MnemoraError
from mnemora.cli import service as configured_service

st.set_page_config(page_title="Mnemora — Agent Memory", layout="wide")
st.title("Mnemora")
st.caption("Local-first agent memory · SQLite · no model required")

path = os.environ.get(
    "MNEMORA_DB", str(Path.home() / ".local" / "share" / "mnemora" / "memory.sqlite3")
)
credential = os.environ.get("MNEMORA_CREDENTIAL")
try:
    service = configured_service(Namespace(db=path, credential=credential))
except MnemoraError as exc:
    st.error(str(exc))
    st.stop()

namespace = st.sidebar.text_input("Namespace", value="default")
if st.sidebar.button("Refresh"):
    st.rerun()

memory_tab, graph_tab, review_tab, agents_tab, audit_tab, health_tab = st.tabs(
    ["Memory", "Graph", "Review", "Agents", "Audit", "Health"]
)

with memory_tab:
    query = st.text_input("Search", placeholder="Search text or exact ID")
    if st.button("Search", key="search"):
        try:
            result = service.search(query, namespace_id=namespace)
            st.json(result)
        except MnemoraError as exc:
            st.error(str(exc))
    content = st.text_area("Append observation")
    if st.button("Append", disabled=not content.strip()):
        try:
            result = service.append(content, namespace_id=namespace)
            st.success(f"Stored {result['memory_id']} ({result['status']})")
        except MnemoraError as exc:
            st.error(str(exc))
    try:
        st.dataframe(service.list_recent(namespace), use_container_width=True)
    except MnemoraError as exc:
        st.info(str(exc))
    uploaded = st.file_uploader("Import CortexKG or Mnemora JSON", type=["json"])
    if uploaded is not None:
        try:
            with tempfile.TemporaryDirectory() as temp:
                source = Path(temp) / "upload.json"
                source.write_bytes(uploaded.getvalue())
                report = service.import_file(source, namespace_id=namespace, dry_run=True)
                st.json(report)
                if st.button("Apply import"):
                    st.json(service.import_file(source, namespace_id=namespace))
        except MnemoraError as exc:
            st.error(str(exc))
    try:
        data = service.export(namespace)
        st.download_button(
            "Export JSON",
            json.dumps(data, ensure_ascii=False, indent=2),
            file_name="mnemora.json",
            mime="application/json",
        )
    except MnemoraError:
        pass

with graph_tab:
    try:
        graph = service.graph(namespace)
        st.subheader("Entities")
        st.dataframe(graph["nodes"], use_container_width=True)
        st.subheader("Relations")
        st.dataframe(graph["edges"], use_container_width=True)
    except MnemoraError as exc:
        st.info(str(exc))

with review_tab:
    target = st.text_input("Memory, relation or proposal ID")
    target_type = st.selectbox("Target type", ["memory", "relation", "proposal"])
    status = st.selectbox("Review status", ["accepted", "rejected", "superseded", "archived"])
    if st.button("Review", disabled=not target):
        try:
            st.json(service.review(target, status, target_type=target_type))
        except MnemoraError as exc:
            st.error(str(exc))

with agents_tab:
    try:
        st.dataframe(service.agent_list(), use_container_width=True)
        name = st.text_input("Agent name")
        role = st.selectbox("Role", ["reader", "writer", "curator", "owner"])
        if st.button("Create agent", disabled=not name):
            created = service.agent_create(name, role_name=role, namespace_id=namespace)
            st.warning("Credential is displayed once; store it securely.")
            st.code(created["token"])
            st.json({k: v for k, v in created.items() if k != "token"})
    except MnemoraError as exc:
        st.info(str(exc))

with audit_tab:
    try:
        st.dataframe(service.audit(namespace), use_container_width=True)
    except MnemoraError as exc:
        st.info(str(exc))

with health_tab:
    st.json(service.status())
    st.json(service.db.integrity())
