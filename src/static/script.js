
// Get HTML elements
const chatBox = document.getElementById("chat-box");
const userInput = document.getElementById("user-input");
const sendBtn = document.getElementById("send-btn");

// Function to display a message in the chat
function addMessage(message, className) {

    // Create a new message element
    const messageElement = document.createElement("div");

    // Assign the message style
    messageElement.className = className;

    // Add message text safely
    messageElement.textContent = message;

    // Display the message
    chatBox.appendChild(messageElement);

    // Scroll to the latest message
    chatBox.scrollTop = chatBox.scrollHeight;
}

// Function to send a message
function sendMessage() {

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

    // Temporary chatbot response
    addMessage(
        "Thank you for your question! Our admission assistant is being developed.",
        "bot-message"
    );
}

// Send message when button is clicked
sendBtn.addEventListener("click", sendMessage);

// Send message when Enter key is pressed
userInput.addEventListener("keypress", function(event) {

    if (event.key === "Enter") {
        sendMessage();
    }

});