"""Shared cached DB connection for Streamlit pages (check_same_thread=False -- see
db/connection.py docstring for why the dashboard needs this and the pipeline doesn't).
"""
from __future__ import annotations

import sqlite3

import streamlit as st

from allsvenskan_fantasy.config import load_config
from allsvenskan_fantasy.db.connection import get_connection


@st.cache_resource
def get_dashboard_connection() -> sqlite3.Connection:
    config = load_config()
    return get_connection(config.db_path, check_same_thread=False)
