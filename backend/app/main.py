"""
AI Success Insights API - Complete implementation matching specification.
FastAPI + SQLModel + explainable health scoring
"""
import io
import json
import os
import time
from datetime import datetime
from typing import List, Optional

import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select, delete

from .database import get_db, init_db
from . import models, schemas, health_scoring
from .ai_service import ai_service

# Load environment variables from .env file
load_dotenv()

app = FastAPI(
    title="AI Success Insights API",
    description="Customer Success Analytics with Explainable Health Scoring",
    version="2.0.0"
)
