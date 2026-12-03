
// Get HTML elements
const chatBox = document.getElementById("chat-box");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");


// Safely append plain text with clickable http/https URLs (no innerHTML)
function appendFormattedText(container, text) {
    const urlPattern = /(https?:\/\/[^\s<>"']+)/g;
    let lastIndex = 0;
    let match;

    while ((match = urlPattern.exec(text)) !== null) {
        if (match.index > lastIndex) {
            container.appendChild(
                document.createTextNode(text.slice(lastIndex, match.index))
            );
        }

        // Trim trailing punctuation that is not part of the URL
        let rawUrl = match[0];
        let trailing = "";
        while (rawUrl.length > 0 && /[.,;:!?)]$/.test(rawUrl)) {
            trailing = rawUrl.slice(-1) + trailing;
            rawUrl = rawUrl.slice(0, -1);
        }

        if (rawUrl) {
            const link = document.createElement("a");
            link.href = rawUrl;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            link.className = "chat-link";
            link.textContent = rawUrl;
            container.appendChild(link);
        }

        if (trailing) {
            container.appendChild(document.createTextNode(trailing));
        }

        lastIndex = urlPattern.lastIndex;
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

    // Normalize line endings and provide a friendly fallback if empty
    const formattedMessage =
        typeof message === "string" && message.trim() !== ""
            ? message.replace(/\r\n/g, "\n")
            : "Sorry, I couldn't find an answer for that right now. Please try rephrasing your question.";

    // Add message text safely with clickable source URLs
    appendFormattedText(messageElement, formattedMessage);

    // Display the message
    chatBox.appendChild(messageElement);

    // Scroll to the latest message
    chatBox.scrollTop = chatBox.scrollHeight;
}


// Function to send a message to Flask
async function sendMessage() {

    // Get user input and remove extra spaces
    const message = userInput.value.trim();

    // Check whether input is empty
    if (message === "") {
        return;
    }

    // Display the user's message
    addMessage(message, "user-message");

    // Clear the input box
    userInput.value = "";

    // Disable button while waiting for response
    sendBtn.disabled = true;

    try {

        // Send the user's message to the Flask Chat API
        const response = await fetch("/api/chat", {
            method: "POST",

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

        // Enable the Send button again and refocus input
        sendBtn.disabled = false;
        userInput.focus();
    }
}


// Send message when button is clicked
sendBtn.addEventListener("click", sendMessage);


// Send message when Enter key is pressed
userInput.addEventListener("keydown", function(event) {

    if (event.key === "Enter") {
        event.preventDefault();
        sendMessage();
    }

});
