import streamlit as st
import pandas as pd
import json
import uuid
import time
from groq import Groq
import firebase_admin
from firebase_admin import credentials, firestore

# 페이지 설정
st.set_page_config(page_title="노인 일자리 매칭 도움 AI", page_icon="👵👴", layout="wide")

# Firestore 연동
if not firebase_admin._apps:
    cred_dict = dict(st.secrets["firebase"])
    cred_dict["private_key"] = cred_dict["private_key"].replace("\\n", "\n")
    cred = credentials.Certificate(cred_dict)
    firebase_admin.initialize_app(cred)

db = firestore.client()

# Groq API 연동
st.sidebar.title("🔑 API 설정")
if "GROQ_API_KEY" in st.secrets and st.secrets["GROQ_API_KEY"]:
    groq_api_key = st.secrets["GROQ_API_KEY"]
    st.sidebar.success("✅ AI 엔진(Groq) 연결됨")
else:
    groq_api_key = st.sidebar.text_input(
        "Groq API Key 입력",
        type="password",
        help="console.groq.com에서 발급받은 API 키(gsk_...)를 입력하세요."
    )

def get_groq_client(api_key):
    if not api_key:
        return None
    return Groq(api_key=api_key.strip())

# 2026 사업분류코드 및 기본 채용 조건
LITERACY_CODES = {"B-02", "B-09", "B-12"}
WALKING_CODES = {"A-02", "A-13", "A-16", "A-18", "A-08", "B-08", "E-13", "E-14", "E-15"}
HOURS_CODES = {f"E-0{i}" if i < 10 else f"E-{i}" for i in range(1, 13)}

RAW_BUSINESS_DATA = [
    ("A-01", "공익활동", "노노케어(정서지원)", "취약노인 가구를 방문하여 안부확인 및 말벗, 정서관리 등 수행"),
    ("A-02", "공익활동", "노노케어(활동지원)", "취약노인 가구를 방문하여 수혜노인 활동 지원 및 일상동행, 생활실태 점검 등 수행"),
    ("A-03", "공익활동", "장애인봉사", "지역 내 장애인 가정 및 장애인 보호시설, 학교 내 특수학급 등 지원"),
    ("A-04", "공익활동", "취약가정봉사", "지역 내 다문화가정 및 한부모 가족 상담, 정서지원, 아동보호 서비스 제공"),
    ("A-05", "공익활동", "청소년 선도 봉사", "청소년 비행우발지역 선도 및 상담지원"),
    ("A-06", "공익활동", "생활시설 이용자 지원 봉사", "재가복지시설, 장애인 및 아동생활시설 등 취약계층 이용자 지원"),
    ("A-07", "공익활동", "학교급식 지원봉사", "학생 대상 급식 및 식사예절 지도 등 지원"),
    ("A-08", "공익활동", "스쿨존 교통지원 봉사", "유치원/학교 주변 교통정리, 교통안전 캠페인 및 어린이 안심 등하교 지원"),
    ("A-09", "공익활동", "CCTV상시관제", "학교 내·외부 CCTV 모니터링 후 문제 발생 시 구두보고 및 조치 요청"),
    ("A-10", "공익활동", "보육시설봉사", "보육교사 보조, 생활지도 및 강의 등 지원"),
    ("A-11", "공익활동", "지역아동센터봉사", "지역아동센터 아동의 방과후 교육, 귀가 및 급식 등 지원"),
    ("A-12", "공익활동", "도서관봉사", "국·공립 및 초·중·고등학교 도서관 관리지원"),
    ("A-13", "공익활동", "공원·놀이터 지원봉사", "공원, 놀이터 등 야외 공공시설 관리지원"),
    ("A-14", "공익활동", "문화재 시설 봉사", "지역 문화재 보호, 훼손방지 및 관람편의 제공 지원"),
    ("A-15", "공익활동", "공공업무 및 복지시설 지원봉사", "보건소, 복지기관, 경로당, 유기동물 보호센터 매니저, 위생지원단 등 지원"),
    ("A-16", "공익활동", "지역사회 환경개선 봉사", "지역 내 주거환경 및 생태환경 정화 업무"),
    ("A-17", "공익활동", "자원순환 및 재활용 지원봉사", "아이스팩/커피찌꺼기/종이팩/플라스틱/폐건전지/폐의약품 수거 및 자원순환 봉사"),
    ("A-18", "공익활동", "교통 지원 봉사", "주차 혼잡지역 질서유지 및 계도, 전기차 충전소 관리원 등"),
    ("A-19", "공익활동", "지역사회안전망 구축 지원", "지역사회 방역활동, 안전 위해 요소 점검(지하철, 파손도로) 등"),
    ("A-20", "공익활동", "기타 공공서비스", "기타 분류 안 된 공공서비스 활동"),
    ("A-21", "공익활동", "건강 체조 취미생활 지도", "체육(건강) 및 각종 취미관련 경륜전수 활동"),
    ("A-22", "공익활동", "문화공연 활동", "복지소외지역 또는 각종 생활시설 등 대상 문화 제공활동"),
    ("A-23", "공익활동", "체험 활동 지원", "지역 내 숲 체험 및 문화체험 해설지원 등"),
    ("A-24", "공익활동", "경륜전수 활동", "유아 및 초·중학생 대상 경륜전수 활동"),
    ("A-29", "공익활동", "경로당 배식 지원", "경로당 내 배식 등 지원"),

    ("B-01", "역량활용", "보육시설 운영지원", "어린이집 운영지원"),
    ("B-02", "역량활용", "교육시설 운영지원", "유치원, 초·중·고등학교, 대학, 평생교육시설 등 운영지원"),
    ("B-03", "역량활용", "돌봄·양육·생활시설 운영지원", "공동육아나눔터, 다함께돌봄센터, 지역아동센터, 보육원, 건강가정지원센터 등 운영지원"),
    ("B-04", "역량활용", "노인시설 운영지원", "노인복지시설, 재가노인복지시설, 치매안심센터 등 운영 및 노인맞춤돌봄서비스 지원"),
    ("B-05", "역량활용", "장애인시설 운영지원", "장애인 거주시설, 자립생활지원시설, 직업재활시설 등 운영지원"),
    ("B-06", "역량활용", "국가·지자체·공공단체 시설 운영지원", "행정복지센터, 의료시설, 치안시설, 우체국, 소방서 등 운영지원"),
    ("B-07", "역량활용", "지역 시설·기관 운영지원", "지역 내 사회적경제조직, 수요처 운영지원 및 복지 서비스 제공"),
    ("B-08", "역량활용", "안전관리 지원", "디지털 교통안전 도우미, 바다안전순찰대, 승강기안전단, 치안지킴이 등 안전점검"),
    ("B-09", "역량활용", "보건관리 지원", "건강의료서비스매니저, 디지털 헬스케어 매니저, 자살예방 상담원 등 보건증진 지원"),
    ("B-10", "역량활용", "환경보존 지원", "나눔자원관리, 산림자원보존사업단, 생태도슨트 등 환경보존 활동"),
    ("B-11", "역량활용", "돌봄 지원", "고독사예방게이트키퍼, 발달장애인 활동매니저, 온동네 초등돌봄(늘봄학교), 응급안전 지킴이 등"),
    ("B-12", "역량활용", "국민편의 지원", "다문화 정착지원, 공항서포터즈, 금융업무지원, 연금가이드, 점자 도우미 등 서비스 안내"),

    ("E-01", "공동체사업단", "식품제조-간식류", "식재료를 활용하여 간식류 식품 제조 및 판매"),
    ("E-02", "공동체사업단", "식품제조-참기름 및 장류", "참기름, 장류 등 식품 제조 및 판매"),
    ("E-03", "공동체사업단", "식품제조-도시락 및 반찬류", "도시락 및 반찬류 식품 제조 및 판매"),
    ("E-04", "공동체사업단", "식품제조-기타", "기타 식품 제조 및 판매"),
    ("E-05", "공동체사업단", "공산품제작-비누류", "규격에 맞춘 비누류 공산품 제작 및 판매"),
    ("E-06", "공동체사업단", "공산품제작-봉제제품", "봉제제품 제작 및 판매"),
    ("E-07", "공동체사업단", "매장운영-카페", "소규모 실버 카페 매장 운영"),
    ("E-08", "공동체사업단", "매장운영-음식점", "소규모 음식점 매장 운영"),
    ("E-09", "공동체사업단", "매장운영-매점(편의점)", "소규모 매점 및 편의점 운영"),
    ("E-10", "공동체사업단", "매장운영-기타", "기타 소규모 매장 및 점포 운영"),
    ("E-11", "공동체사업단", "지역영농", "유·휴경지를 활용하여 콩, 고사리 등 농산물 공동 경작 및 판매"),
    ("E-12", "공동체사업단", "기타 공산품제조/서비스", "사업 수익을 통해 재화 및 기타 서비스 제공"),
    ("E-13", "공동체사업단", "운송-아파트 택배", "아파트 단지 내 택배 물품 배송 및 집하"),
    ("E-14", "공동체사업단", "운송-지하철 택배", "지하철을 이용하여 각종 수하물 및 서류 배달"),
    ("E-15", "공동체사업단", "운송-기타", "기타 물품 운송 및 배달 서비스"),
    ("E-16", "공동체사업단", "이미용 서비스", "이미용 서비스 제공"),
    ("E-17", "공동체사업단", "세차 서비스", "차량 세차 서비스 제공"),
    ("E-18", "공동체사업단", "세탁 서비스", "세탁 서비스 제공"),
    ("E-19", "공동체사업단", "기타 서비스", "기타 공동체사업단 서비스 제공")
]

BUSINESS_CODES = {}
for code, category, name, desc in RAW_BUSINESS_DATA:
    BUSINESS_CODES[code] = {
        "category": category,
        "name": name,
        "desc": desc,
        "req_walking": code in WALKING_CODES,
        "req_literacy": code in LITERACY_CODES,
        "is_hours": code in HOURS_CODES
    }

# 세션 초기화
INITIAL_CHAT = [
    {"role": "assistant", "content": "안녕하세요, 어르신! 반갑습니다. 프로필 작성을 도와드릴 도우미입니다. 글자로 쓰시거나 마이크를 눌러 말씀해 주세요. 먼저, 현재 어느 지역(시/군/구)에 살고 계신가요?"}
]
if "chat_history" not in st.session_state:
    st.session_state.chat_history = list(INITIAL_CHAT)

if "user_id" not in st.session_state:
    st.session_state.user_id = f"senior_{str(uuid.uuid4())[:8]}"

# Firebase 읽기/쓰기/삭제 함수
def get_jobs_from_firestore():
    docs = db.collection("db1_jobs").stream()
    jobs = []
    for doc in docs:
        d = doc.to_dict()
        d["id"] = doc.id
        jobs.append(d)
    return sorted(jobs, key=lambda x: x.get("id", ""))

def save_job_to_firestore(job_data):
    doc_ref = db.collection("db1_jobs").document(job_data["id"])
    doc_ref.set(job_data)

def delete_job_from_firestore(job_id):
    db.collection("db1_jobs").document(job_id).delete()
    db.collection("db2_preferences").document(job_id).delete()

def save_senior_profile_to_firestore(profile_data):
    doc_ref = db.collection("db2_seniors").document(st.session_state.user_id)
    doc_ref.set(profile_data)

def get_senior_profile_from_firestore():
    doc = db.collection("db2_seniors").document(st.session_state.user_id).get()
    return doc.to_dict() if doc.exists else None

def delete_senior_profile_from_firestore():
    db.collection("db2_seniors").document(st.session_state.user_id).delete()

def increment_b_index_in_firestore(job_id):
    pref_ref = db.collection("db2_preferences").document(job_id)
    doc = pref_ref.get()
    if doc.exists:
        pref_ref.update({"select_count": firestore.Increment(1)})
    else:
        pref_ref.set({"select_count": 1})

def get_preferences_from_firestore():
    docs = db.collection("db2_preferences").stream()
    return {doc.id: doc.to_dict() for doc in docs}

# Groq Whisper 음성 인식 (천안/충청도 사투리 특화)
def transcribe_audio_with_groq(client, audio_file):
    try:
        transcription = client.audio.transcriptions.create(
            file=(audio_file.name, audio_file.getvalue()),
            model="whisper-large-v3",
            language="ko",
            prompt=(
                "충청남도 천안시 어르신 구직 인터뷰입니다. 충청도 사투리와 구어체가 포함됩니다. "
                "예: 천안시 서북구, 동남구, 성환, 병천, 직산, 입장, 불당동, 신부동, 쌍용동. "
                "어미 및 표현: 괜찮유, 아파유, 뻐근해유, 해봤슈, 그렇쥬, 워디, 얼매나, 시방, "
                "반찬 좀 맹글었슈, 애들 좀 봐줬슈, 일 좀 할라구유, 글자는 잘 몰라유, 허리가 션찮아유, 다리가 후들거려유."
            ),
            temperature=0.0
        )
        return transcription.text.strip()
    except Exception as e:
        st.error(f"⚠️ 음성 인식 중 오류가 발생했습니다: {e}")
        return None

# Groq API 호출 헬퍼
def call_groq_safe(client, messages, temperature=0.7, json_mode=False):
    priority_models = [
        "openai/gpt-oss-120b",
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-20b",
    ]
    exclude_keywords = ("whisper", "guard", "safeguard", "orpheus", "tts")

    try:
        available = [
            m.id for m in client.models.list().data
            if not any(k in m.id.lower() for k in exclude_keywords)
        ]
    except Exception:
        available = []

    models = [m for m in priority_models if not available or m in available]
    for m in available:
        if m not in models:
            models.append(m)
    if not models:
        models = priority_models

    last_error = None
    for model_name in models:
        for attempt in range(2):
            try:
                kwargs = {
                    "model": model_name,
                    "messages": messages,
                    "temperature": temperature,
                }
                if json_mode:
                    kwargs["response_format"] = {"type": "json_object"}
                response = client.chat.completions.create(**kwargs)
                return response.choices[0].message.content
            except Exception as e:
                last_error = e
                err_str = str(e)
                if "429" in err_str or "503" in err_str:
                    time.sleep(1.5)
                    continue
                break
    raise last_error

# 기타 채용 조건 일치도 점수 계산 (Groq)
def calculate_a_index_with_llm(client, senior_exps, job_extras):
    exact_matched = list(set(job_extras).intersection(set(senior_exps
