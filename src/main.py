import gradio as gr


def chat(message, history):

    print("Current message:", message)
    print("History:", history)

    return f"You said: {message}"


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
  const attach = () => {
    const box = document.querySelector('textarea[data-testid="textbox"]') || document.querySelector("textarea");
    if (!box) { setTimeout(attach, 300); return; }
    new MutationObserver(() => {
      if (!box.disabled && document.activeElement !== box) box.focus();
    }).observe(box, { attributes: true, attributeFilter: ["disabled"] });
    box.focus();
  };
  attach();
}
"""

if __name__ == "__main__":
    demo.launch(theme=theme, css=CSS, js=KEEP_FOCUS_JS)
