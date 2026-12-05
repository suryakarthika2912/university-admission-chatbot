
// Get HTML elements
const chatBox = document.getElementById("chat-box");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");
const resetChatBtn = document.getElementById("reset-chat-btn");
const csrfMeta = document.querySelector('meta[name="csrf-token"]');

const INITIAL_GREETING =
    "Hello! Welcome to KGiSL Institute of Technology.\n" +
    "How can I help you with admissions, courses, eligibility, or FAQs today?";

let csrfToken = csrfMeta ? csrfMeta.getAttribute("content") || "" : "";
let isSending = false;
let isResetting = false;


function createSafeLink(url, label) {
    if (!/^https?:\/\//i.test(url)) {
        return document.createTextNode(label || url);
    }
    const link = document.createElement("a");
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.className = "chat-link";
    link.textContent = label || url;
    return link;
}


// Safely append plain text with Markdown bold (**text**), Markdown links ([text](url)),
// and bare http/https URLs using DOM nodes only (never innerHTML)
function appendFormattedText(container, text, insideStrong = false) {
    const tokenPattern = /\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)|\*\*([^*\n]+)\*\*|(https?:\/\/[^\s<>"']+)/g;
    let lastIndex = 0;
    let match;

    while ((match = tokenPattern.exec(text)) !== null) {
        if (match.index > lastIndex) {
            container.appendChild(
                document.createTextNode(text.slice(lastIndex, match.index))
            );
        }

        if (match[1] !== undefined && match[2] !== undefined) {
            // Markdown link: [label](https://...)
            container.appendChild(createSafeLink(match[2], match[1]));
        } else if (match[3] !== undefined && !insideStrong) {
            // Markdown bold: **content**
            const strong = document.createElement("strong");
            appendFormattedText(strong, match[3], true);
            container.appendChild(strong);
        } else if (match[4] !== undefined) {
            // Bare URL with trailing punctuation trimmed safely
            let rawUrl = match[4];
            let trailing = "";
            while (rawUrl.length > 0 && /[.,;:!?)]$/.test(rawUrl)) {
                trailing = rawUrl.slice(-1) + trailing;
                rawUrl = rawUrl.slice(0, -1);
            }
            if (rawUrl) {
                container.appendChild(createSafeLink(rawUrl, rawUrl));
            }
            if (trailing) {
                container.appendChild(document.createTextNode(trailing));
            }
        } else {
            container.appendChild(document.createTextNode(match[0]));
        }

        lastIndex = tokenPattern.lastIndex;
    }

    if (lastIndex < text.length) {
        container.appendChild(document.createTextNode(text.slice(lastIndex)));
    }
}


// Function to display a message in the chat
function addMessage(message, className) {

    // Create a new message element
    const messageElement = document.createElement("div");

    // Assign the message style
    messageElement.className = className;

    // Preserve line breaks in multi-line responses (courses, eligibility, FAQs)
    messageElement.style.whiteSpace = "pre-line";

    // Normalize line endings, collapse excessive blank lines, and provide a friendly fallback
    const formattedMessage =
        typeof message === "string" && message.trim() !== ""
            ? message.replace(/\r\n/g, "\n").replace(/\n{3,}/g, "\n\n").trim()
            : "Sorry, I couldn't find an answer for that right now. Please try rephrasing your question.";

    // Add message text safely with clickable source URLs
    appendFormattedText(messageElement, formattedMessage);

    // Display the message
    chatBox.appendChild(messageElement);

    // Scroll to the latest message after layout update
    chatBox.scrollTop = chatBox.scrollHeight;
    if (typeof requestAnimationFrame === "function") {
        requestAnimationFrame(() => {
            chatBox.scrollTop = chatBox.scrollHeight;
        });
    }
}


// Function to send a message to Flask
async function sendMessage() {
    if (isSending || isResetting || sendBtn.disabled) {
        return;
    }

    // Get user input and remove extra spaces
    const message = userInput.value.trim();

    // Check whether input is empty
    if (message === "") {
        return;
    }

    isSending = true;

    // Display the user's message
    addMessage(message, "user-message");

    // Clear the input box
    userInput.value = "";

    // Disable button while waiting for response
    sendBtn.disabled = true;
    if (resetChatBtn) {
        resetChatBtn.disabled = true;
    }

    try {

        // Send the user's message to the Flask Chat API
        const response = await fetch("/api/chat", {
            method: "POST",
            credentials: "same-origin",

            // Tell Flask that we are sending JSON
            headers: {
                "Content-Type": "application/json"
            },

            // Convert the message into JSON format
            body: JSON.stringify({
                message: message
            })
        });

        // Convert Flask response into JSON
        const data = await response.json();

        // Check whether the API returned an error
        if (!response.ok) {
            addMessage(
                (data && data.error) || "Sorry, something went wrong. Please try again.",
                "bot-message"
            );
            return;
        }

        // Display the chatbot's response or a friendly fallback if unavailable
        const reply =
            data && typeof data.bot_response === "string" && data.bot_response.trim() !== ""
                ? data.bot_response
                : "I'm sorry, I couldn't find an answer to that question. Could you please rephrase it?";

        addMessage(reply, "bot-message");

    } catch (error) {

        // Display an error if the API request fails
        addMessage(
            "Unable to connect to the admission assistant. Please try again.",
            "bot-message"
        );

        // Log error details in the browser console
        console.error("Chat API error:", error);

    } finally {

        // Enable the controls again and refocus input
        isSending = false;
        sendBtn.disabled = false;
        if (resetChatBtn) {
            resetChatBtn.disabled = false;
        }
        userInput.focus();
    }
}


// Restore active session conversation after page refresh
async function loadChatHistory() {
    try {
        const response = await fetch("/api/chat/history", {
            method: "GET",
            credentials: "same-origin"
        });
        if (!response.ok) {
            return;
        }
        const data = await response.json();
        if (data && typeof data.csrf_token === "string" && data.csrf_token) {
            csrfToken = data.csrf_token;
        }
        if (data && Array.isArray(data.messages) && data.messages.length > 0) {
            chatBox.textContent = "";
            addMessage(INITIAL_GREETING, "bot-message");
            data.messages.forEach((msg) => {
                const cssClass = msg.role === "user" ? "user-message" : "bot-message";
                addMessage(msg.content, cssClass);
            });
        }
    } catch (error) {
        console.error("Failed to load conversation history:", error);
    }
}


// Reset active conversation and clear UI chat messages
async function resetConversation() {
    if (isSending || isResetting) {
        return;
    }

    isResetting = true;
    sendBtn.disabled = true;
    if (resetChatBtn) {
        resetChatBtn.disabled = true;
    }

    try {
        const response = await fetch("/api/chat/reset", {
            method: "POST",
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "X-CSRF-Token": csrfToken
            }
        });
        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            addMessage(
                (data && data.error) || "Unable to start a new conversation right now. Please try again.",
                "bot-message"
            );
            return;
        }

        if (data && typeof data.csrf_token === "string" && data.csrf_token) {
            csrfToken = data.csrf_token;
        }

        chatBox.textContent = "";
        addMessage(INITIAL_GREETING, "bot-message");
    } catch (error) {
        addMessage(
            "Unable to start a new conversation right now. Please try again.",
            "bot-message"
        );
        console.error("Reset conversation error:", error);
    } finally {
        isResetting = false;
        sendBtn.disabled = false;
        if (resetChatBtn) {
            resetChatBtn.disabled = false;
        }
        userInput.focus();
    }
}


// Send message when button is clicked
sendBtn.addEventListener("click", sendMessage);

if (resetChatBtn) {
    resetChatBtn.addEventListener("click", resetConversation);
}


// Send message when Enter key is pressed
userInput.addEventListener("keydown", function(event) {

    if (event.key === "Enter") {
        event.preventDefault();
        sendMessage();
    }

});

if (typeof document.addEventListener === "function") {
    document.addEventListener("DOMContentLoaded", loadChatHistory);
}
