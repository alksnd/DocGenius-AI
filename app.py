import os
import streamlit as st
from dotenv import load_dotenv
from google import genai
from src.pdf_engine import extract_pdf_pages, build_chunks, retrieve_chunks

load_dotenv()

st.set_page_config(page_title="DocGenius AI", page_icon="📚", layout="wide")

st.markdown("""
<style>
:root { --ink:#172033; --muted:#667085; --accent:#6759d6; }
.block-container {max-width: 1180px; padding-top: 2rem;}
.hero {padding: 1.6rem 1.8rem; border-radius: 20px; background: linear-gradient(120deg,#171d35,#39336f); color:white; margin-bottom:1.2rem;}
.hero h1 {font-size:2.1rem; margin:0 0 .35rem 0; color:white;}
.hero p {margin:0; color:#e4e3ff;}
[data-testid="stSidebar"] {background:#f7f7fc;}
.stButton>button {border-radius:10px;}
.small-muted {color:#667085; font-size:.9rem;}
</style>
<div class="hero"><h1>📚 DocGenius AI</h1><p>افهم مستنداتك، اسأل عنها، واستخرج المعرفة منها — مع إجابات مرتبطة بصفحات الملف.</p></div>
""", unsafe_allow_html=True)

with st.sidebar:
    st.header("إعدادات المستند")
    language = st.selectbox("لغة الإجابة", ["العربية", "English", "لغة السؤال"], index=0)
    model_name = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    st.caption(f"النموذج: {model_name}")
    st.divider()
    st.markdown("**الخصوصية**")
    st.caption("تتم معالجة الملف داخل جلسة التطبيق. عند إرسال سؤال، تُرسل المقاطع المسترجعة إلى Gemini لتوليد الإجابة.")
    if st.button("مسح المستند والمحادثة", use_container_width=True):
        for key in ("doc_name", "chunks", "messages", "page_count"):
            st.session_state.pop(key, None)
        st.rerun()

api_key = os.getenv("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY", "")
if not api_key:
    st.info("للبدء، أضف مفتاح Gemini API في ملف ‎`.env`‎ باسم `GEMINI_API_KEY`، أو في Secrets عند النشر.")
    st.code("GEMINI_API_KEY=ضع_مفتاحك_هنا\nGEMINI_MODEL=gemini-2.5-flash", language="bash")
    st.markdown("يمكن إنشاء المفتاح من [Google AI Studio](https://aistudio.google.com/apikey). لا تضع المفتاح داخل الكود أو تشاركه مع الآخرين.")
    st.stop()

client = genai.Client(api_key=api_key)

left, right = st.columns([1.05, 1.6], gap="large")
with left:
    st.subheader("1. ارفع مستندك")
    uploaded = st.file_uploader("اختر ملف PDF", type=["pdf"], help="النسخة الحالية تقبل ملفات PDF النصية.")
    if uploaded is not None:
        if st.button("تحليل المستند", type="primary", use_container_width=True):
            with st.spinner("نقرأ الصفحات ونجهّز المقاطع..."):
                try:
                    pages = extract_pdf_pages(uploaded.getvalue())
                    chunks = build_chunks(pages)
                    if not chunks:
                        st.error("لم نعثر على نص قابل للاستخراج. قد يكون الملف ممسوحاً ضوئياً ويحتاج OCR.")
                    else:
                        st.session_state.doc_name = uploaded.name
                        st.session_state.chunks = chunks
                        st.session_state.page_count = len(pages)
                        st.session_state.messages = []
                        st.success("تم تجهيز المستند بنجاح.")
                except Exception as exc:
                    st.error(f"تعذر قراءة الملف: {exc}")
    if st.session_state.get("chunks"):
        st.success(f"المستند: {st.session_state.doc_name}")
        a, b = st.columns(2)
        a.metric("عدد الصفحات", st.session_state.page_count)
        b.metric("المقاطع", len(st.session_state.chunks))
        st.caption("ملاحظة: ملفات PDF المصوّرة تحتاج إلى إضافة OCR في مرحلة لاحقة.")
    else:
        st.markdown('<p class="small-muted">ارفع ملفاً ثم اضغط «تحليل المستند» لبدء المحادثة.</p>', unsafe_allow_html=True)

with right:
    st.subheader("2. اسأل المستند")
    if not st.session_state.get("chunks"):
        st.info("ستظهر المحادثة هنا بعد تحليل ملف PDF.")
    else:
        for message in st.session_state.get("messages", []):
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
                if message.get("sources"):
                    with st.expander("المصادر داخل الملف"):
                        for source in message["sources"]:
                            st.markdown(f"- الصفحة **{source['page']}**")
                            st.caption(source["text"][:450] + ("…" if len(source["text"]) > 450 else ""))
        question = st.chat_input("اكتب سؤالك عن محتوى الملف...")
        if question:
            st.session_state.messages.append({"role": "user", "content": question})
            with st.chat_message("user"):
                st.markdown(question)
            with st.chat_message("assistant"):
                with st.spinner("أبحث في المستند وأجهز الإجابة..."):
                    try:
                        matches = retrieve_chunks(question, st.session_state.chunks, top_k=5)
                        context = "\n\n".join([f"[الصفحة {m['page']}]\n{m['text']}" for m in matches])
                        history = st.session_state.messages[-7:-1]
                        history_text = "\n".join([f"{m['role']}: {m['content']}" for m in history])
                        lang_rule = {"العربية":"أجب باللغة العربية.", "English":"Answer in English.", "لغة السؤال":"Answer in the language used in the question."}[language]
                        prompt = f"""أنت مساعد متخصص في فهم المستندات. أجب اعتماداً حصراً على سياق المستند أدناه.
إذا لم يتضمن السياق إجابة كافية، قل بوضوح إن المعلومة غير موجودة في النص المتاح ولا تخمّن.
اذكر أرقام الصفحات ذات الصلة في إجابتك بصيغة (ص. X). ميّز بين ما يقوله المستند وأي استنتاج.
{lang_rule}

سياق المحادثة السابق:
{history_text or 'لا يوجد'}

مقاطع المستند:
{context}

سؤال المستخدم: {question}
"""
                        response = client.models.generate_content(model=model_name, contents=prompt)
                        answer = response.text or "لم أتمكن من إنشاء إجابة نصية."
                        st.markdown(answer)
                        sources = [{"page": m["page"], "text": m["text"]} for m in matches]
                        with st.expander("المصادر داخل الملف"):
                            for source in sources:
                                st.markdown(f"- الصفحة **{source['page']}**")
                                st.caption(source["text"][:450] + ("…" if len(source["text"]) > 450 else ""))
                        st.session_state.messages.append({"role":"assistant", "content":answer, "sources":sources})
                    except Exception as exc:
                        st.error(f"حدث خطأ أثناء الاتصال بخدمة الذكاء الاصطناعي: {exc}")
