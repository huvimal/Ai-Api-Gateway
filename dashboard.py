import gradio as gr
import httpx

GATEWAY = "http://127.0.0.1:8080"

def ask(message, user_id, tier, use_cache):
    if not message.strip():
        return "⚠️ Nhập câu hỏi!", "", "", "", ""
    try:
        r = httpx.post(f"{GATEWAY}/v1/chat", json={
            "message": message, "user_id": user_id or "demo",
            "model_tier": tier.lower(), "use_cache": use_cache
        }, timeout=30.0)
        d = r.json()
        status = "🟢 CACHE HIT" if d.get("cached") else "🔴 API CALL"
        return (
            d.get("answer",""),
            f"{status} | {d.get('latency_ms',0)}ms",
            d.get("model_used",""),
            str(d.get("tokens",0)),
            f"${d.get('estimated_cost',0):.6f}"
        )
    except Exception as e:
        return f"❌ {e}", "", "", "", ""

def metrics():
    try:
        m = httpx.get(f"{GATEWAY}/v1/metrics", timeout=5.0).json()
        return (f"📊 Total Requests: {m.get('total_requests',0)}\n"
                f"🟢 Cache Hit Rate: {m.get('cache_hit_rate','0%')}\n"
                f"💰 Total Cost: ${m.get('total_cost_usd',0)}\n"
                f"⚡ Avg Latency: {m.get('avg_latency_ms',0)}ms\n"
                f"🗄️  Cached: {m.get('cached_responses',0)}")
    except:
        return "⚠️ Chạy python gateway.py trước!"

with gr.Blocks(title="AI Gateway Dashboard") as demo:
    gr.Markdown("# 🚀 AI API Gateway\nCaching + Model Routing + Cost Tracking")

    with gr.Tab("💬 Test"):
        with gr.Row():
            with gr.Column(scale=2):
                msg  = gr.Textbox(label="Câu hỏi", lines=2)
                uid  = gr.Textbox(label="User ID", value="user_demo")
                tier = gr.Dropdown(["Auto","Fast","Medium","Smart"], value="Auto", label="Model")
                use_cache = gr.Checkbox(label="Dùng cache", value=True)
                btn  = gr.Button("🔍 Gửi", variant="primary")
            with gr.Column(scale=1):
                ans    = gr.Textbox(label="Câu trả lời", lines=5, interactive=False)
                status = gr.Textbox(label="Cache status", interactive=False)
                model  = gr.Textbox(label="Model used", interactive=False)
                tok    = gr.Textbox(label="Tokens", interactive=False)
                cost   = gr.Textbox(label="Cost", interactive=False)

        gr.Examples([
            ["2 + 2 = ?", "user1", "Auto", True],
            ["2 + 2 = ?", "user1", "Auto", True],
            ["Phân tích ưu nhược điểm RAG vs Fine-tuning", "user1", "Auto", True],
        ], inputs=[msg, uid, tier, use_cache], label="💡 Test cache hit")

        btn.click(fn=ask, inputs=[msg, uid, tier, use_cache],
                  outputs=[ans, status, model, tok, cost])

    with gr.Tab("📊 Metrics"):
        refresh = gr.Button("🔄 Cập nhật", variant="primary")
        out = gr.Textbox(label="Gateway Metrics", lines=8, interactive=False)
        refresh.click(fn=metrics, outputs=[out])

if __name__ == "__main__":
    demo.launch(server_name="127.0.0.1", server_port=7860, inbrowser=True)