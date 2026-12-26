import gradio as gr

from memory import remember_chunks
from model import call_to_model
from retriever import get_top_chunks, get_vectorstore


def chat(message, history, request: gr.Request):

    print("Current message:", message)
    print("History:", history)

    # Chunks for this question, plus the chunks retrieved earlier in this same chat.
    # An empty history means a new conversation, so the remembered chunks are dropped.
    chunks = remember_chunks(
        session_id=request.session_hash if request else "default",
        chunks=get_top_chunks(message),
        new_conversation=not history,
    )
    # for rank, (doc, score) in enumerate(chunks, start=1):
    #     print(doc)

    # call_to_model yields the reply as it is written; passing it on makes Gradio stream it
    yield from call_to_model(message, chunks, history)


# Same interface as before. Only the colours, fonts and corners are restyled.
theme = gr.themes.Soft(
    primary_hue="indigo",
    secondary_hue="teal",
    neutral_hue="slate",
    font=[gr.themes.GoogleFont("Inter"), "ui-sans-serif", "system-ui", "sans-serif"],
    radius_size="lg",
).set(
    body_background_fill="linear-gradient(160deg, #eef2ff 0%, #f8fafc 45%, #ecfeff 100%)",
    body_background_fill_dark="linear-gradient(160deg, #0f172a 0%, #111827 100%)",
    block_shadow="0 8px 30px rgba(79, 70, 229, 0.08)",
    button_primary_background_fill="linear-gradient(135deg, #4f46e5, #0ea5e9)",
    button_primary_background_fill_hover="linear-gradient(135deg, #4338ca, #0284c7)",
    button_primary_text_color="white",
)

CSS = """
.gradio-container h1 {
    font-weight: 800;
    letter-spacing: -0.02em;
    background: linear-gradient(135deg, #4f46e5, #0ea5e9);
    -webkit-background-clip: text;
    background-clip: text;
    color: transparent;
}
.gradio-container .message { border-radius: 16px !important; line-height: 1.55; }
"""

demo = gr.ChatInterface(
    fn=chat,
    title="Bank Chat Assistant",
    description="Ask about loans, card limits, international usage and online banking.",
)


KEEP_FOCUS_JS = """
() => {
  // Gradio locks the message box until its last update arrives, a moment AFTER the final word is
  // shown, and keys pressed in that gap are dropped. This holds those keystrokes and types them
  // into the box as soon as it unlocks, and gives the box focus back every time.
  let pending = "";
  const getBox = () => document.querySelector('textarea[data-testid="textbox"]') || document.querySelector("textarea");

  const flush = () => {
    const box = getBox();
    if (!box || box.disabled) return;
    if (pending) {
      const setValue = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set;
      setValue.call(box, box.value + pending);            // set the value the way Gradio's input listens for
      box.dispatchEvent(new Event("input", { bubbles: true }));
      pending = "";
    }
    if (document.activeElement !== box) box.focus();
    box.setSelectionRange(box.value.length, box.value.length);
  };

  // keys typed while the box is locked are kept instead of lost
  document.addEventListener("keydown", (e) => {
    const box = getBox();
    if (!box || !box.disabled || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key.length === 1) { pending += e.key; e.preventDefault(); }
    else if (e.key === "Backspace") { pending = pending.slice(0, -1); e.preventDefault(); }
  }, true);

  // the box was just unlocked (or replaced)
  new MutationObserver((mutations) => {
    if (mutations.some((m) => m.target.tagName === "TEXTAREA")) flush();
  }).observe(document.body, { subtree: true, attributes: true, attributeFilter: ["disabled"] });

  setInterval(() => { if (pending) flush(); }, 150);       // safety net if the box element was swapped
  const start = () => (getBox() ? flush() : setTimeout(start, 300));
  start();
}
"""

if __name__ == "__main__":
    get_vectorstore()  
    demo.launch(theme=theme, css=CSS, js=KEEP_FOCUS_JS, share=True)
