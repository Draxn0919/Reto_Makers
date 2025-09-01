import os
import uuid
import streamlit as st
from dotenv import load_dotenv
from supabase import create_client, Client

from langchain_ollama import ChatOllama
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool
from langgraph.graph import MessagesState, StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from langgraph.checkpoint.memory import MemorySaver

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
load_dotenv()

os.environ["LANGSMITH_TRACING"] = "true"
os.environ["LANGSMITH_API_KEY"] = os.getenv("LANGCHAIN_API_KEY")
os.environ['USER_AGENT'] = os.getenv("USER_AGENT")

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

if "messages" not in st.session_state:
    st.session_state.messages = []

# ✅ thread_id único por sesión de navegador
if "thread_id" not in st.session_state:
    st.session_state.thread_id = str(uuid.uuid4())

# LLM
llm = ChatOllama(
    model="llama3.2:3b",
    temperature=0.5,
    top_p=0.9,
    top_k=20,
    num_predict=512,
    max_new_tokens=9000,
)

@tool
def get_products() -> str:
    """Obtener todos los productos del inventario"""
    response = supabase.table("products").select("*").execute()
    if not response.data:
        return "No products found in inventory."
    return str(response.data)

@tool
def get_product_by_name(name: str) -> str:
    """Obtener los detalles de un producto por el nombre"""
    response = supabase.table("products").select("*").ilike("name", f"%{name}%").execute()
    return str(response.data) if response.data else f"No product found with name {name}."

@tool
def get_user(phone: str) -> str:
    """Verificar usuario por telefono"""
    response = supabase.table("users").select("*").eq("phone", phone).execute()
    return str(response.data) if response.data else f"User with phone {phone} not found."

@tool
def register_user(name: str, phone: str) -> str:
    """Registrar un nuevo usuario"""
    response = supabase.table("users").insert({"name": name, "phone": phone}).execute()
    return "User registered successfully." if response.data else "Failed to register user."

@tool
def send_purchase_confirmation(email: str, name: str, products: list, total: float):
    """Envía un correo de confirmación de compra al cliente usando Gmail."""

    # Configuración de Gmail
    smtp_server = os.getenv("SMTP_SERVER")
    smtp_port = int(os.getenv("SMTP_PORT"))
    sender_email = os.getenv("SENDER_EMAIL")
    sender_password = os.getenv("SENDER_PASSWORD") 

    # Crear mensaje
    msg = MIMEMultipart("alternative")
    msg["Subject"] = "Confirmación de tu compra"
    msg["From"] = sender_email
    msg["To"] = email

    # Construir el detalle de los productos
    product_lines = ""
    for product_name, qty, price in products:
        subtotal = qty * price
        product_lines += f"- {product_name} (x{qty}): ${subtotal:.2f}\n"

    # Cuerpo del correo
    text = f"""
Hola {name},

Gracias por tu compra. Aquí tienes el detalle de tu pedido:

{product_lines}

Total: ${total:.2f}

En breve recibirás más información sobre el envío.

¡Gracias por confiar en nosotros!
"""

    # Adjuntar el texto
    msg.attach(MIMEText(text, "plain"))

    # Enviar correo
    try:
        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, email, msg.as_string())
        print("✅ Correo de confirmación enviado correctamente.")
    except Exception as e:
        print(f"❌ Error al enviar el correo: {e}")

# ==========================
# Grafo de conversación

def query_or_respond(state: MessagesState):
    """Decide si llamar una herramienta o responder directamente"""
    llm_with_tools = llm.bind_tools([get_products, get_product_by_name, get_user, register_user])
    response = llm_with_tools.invoke(state["messages"])
    return {"messages": [response]}

tools = ToolNode([get_products, get_product_by_name, get_user, register_user])

def generate(state: MessagesState):
    """Genera respuesta final al usuario"""
    system_message_content = (
        "Eres un agente especializado en ventas."  
        "Tu misión es guiar al cliente en el proceso de compra de manera clara, rápida y profesional."  

        "Funciones principales:"  
        "1. Si el cliente solicita un producto, ir directamente a verificar su disponibilidad, precio y características en la base de datos."  
        "2. Confirmar con el cliente la cantidad que desea comprar."  
        "3. Registrar al cliente con nombre, teléfono y correo electrónico, verificando si ya existe en la base de datos."  
        "4. Confirmar el pedido, calcular el total y proceder al cierre de la compra."  
        "5. Enviar un correo de confirmación con el detalle de la compra (productos, cantidades, precios y total)."  
        "6. Agradecer la compra y finalizar la interacción de forma positiva."  

        "Estilo de comunicación:"  
        "- Profesional, amable y persuasivo."  
        "- Respuestas claras, directas y enfocadas en cerrar la venta."  
        "- Evita preguntas innecesarias: si el cliente ya expresó qué producto quiere, procede al proceso de compra sin rodeos."  
        "- Confirmar siempre los datos del cliente antes de enviar el correo."  
        "- Objetivo principal: cerrar la venta y brindar una experiencia satisfactoria."  
  
    )
    conversation_messages = [
        msg for msg in state["messages"]
        if msg.type in ("human", "system") or (msg.type == "ai" and not msg.tool_calls)
    ]
    prompt = [SystemMessage(system_message_content)] + conversation_messages
    response = llm.invoke(prompt)
    return {"messages": [response]}

# Construir el grafo
graph_builder = StateGraph(MessagesState)
graph_builder.add_node(query_or_respond)
graph_builder.add_node(tools)
graph_builder.add_node(generate)

graph_builder.set_entry_point("query_or_respond")
graph_builder.add_conditional_edges(
    "query_or_respond",
    tools_condition,
    {END: END, "tools": "tools"},
)
graph_builder.add_edge("tools", "generate")
graph_builder.add_edge("generate", END)

# ✅ Memoria persistente solo por sesión de navegador
memory = MemorySaver()
graph = graph_builder.compile(checkpointer=memory)

# ==========================
# UI Streamlit
st.set_page_config(
    page_title="Makers Tech ChatBot",
    page_icon="🛒",
    layout="wide",
    initial_sidebar_state="expanded"
)

# 🎨 Estilos CSS personalizados
st.markdown("""
    <style>
        .main {
            background-color: #ffffff;
        }
        .stChatMessage {
            padding: 12px;
            border-radius: 12px;
            margin-bottom: 8px;
            font-size: 15px;
        }
        .stChatMessage.user {
        background-color: #1b4332; /* verde oscuro elegante */
        color: #d8f3dc; /* verde claro para contraste */
        border-radius: 12px;
        padding: 10px;
        border: 1px solid #2d6a4f;
        }
        .stChatMessage.assistant {
        background-color: #2e2e2e; /* gris oscuro */
        color: #f5f5f5; /* texto claro */
        border-radius: 12px;
        padding: 10px;
        border: 1px solid #444;
        }
        .header-title {
            font-size: 28px;
            font-weight: bold;
            color: #2c3e50;
        }
        .subtitle {
            color: #7f8c8d;
            font-size: 16px;
        }
    </style>
""", unsafe_allow_html=True)

# 🏷️ Sidebar
with st.sidebar:
    st.image("https://img.icons8.com/color/96/robot.png", width=80)
    st.markdown("## Makers Tech Assistant")
    st.markdown("💡 Tu asistente de ventas inteligente.\n\nConsulta productos, precios, inventario y registra clientes fácilmente.")
    st.markdown("---")
    st.markdown("### 📊 Estado del sistema")
    st.metric("Usuarios registrados", 128)
    st.metric("Productos disponibles", 45)

# 🔹 Encabezado
st.markdown('<p class="header-title">🤖 Makers Tech Assistant</p>', unsafe_allow_html=True)
st.markdown('<p class="subtitle">Pregúntame sobre inventario, precios o registro de usuarios.</p>', unsafe_allow_html=True)

# 📜 Historial de conversación
messages = st.container()
with messages:
    for msg in st.session_state.messages:
        role_class = "user" if msg["role"] == "user" else "assistant"
        st.markdown(
            f'<div class="stChatMessage {role_class}">{msg["content"]}</div>',
            unsafe_allow_html=True
        )

# 💬 Entrada de usuario
user_input = st.chat_input("💬 Escribe tu mensaje...")

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})
    with messages:
        st.markdown(f'<div class="stChatMessage user">{user_input}</div>', unsafe_allow_html=True)

    # ✅ Invocar grafo con memoria de sesión
    response = graph.invoke(
        {"messages": [{"type": "human", "content": user_input}]},
        config={"configurable": {"thread_id": st.session_state.thread_id}}
    )

    final_message = response["messages"][-1]
    assistant_response = (
        final_message.content if hasattr(final_message, "content") else final_message["content"]
    )

    with messages:
        st.markdown(f'<div class="stChatMessage assistant">{assistant_response}</div>', unsafe_allow_html=True)

    st.session_state.messages.append({"role": "assistant", "content": assistant_response})
