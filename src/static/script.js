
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
            throw new Error(data.error || "Something went wrong.");
        }

        // Display the chatbot's response
        addMessage(data.bot_response, "bot-message");

    } catch (error) {

        // Display an error if the API request fails
        addMessage(
            "Unable to connect to the admission assistant. Please try again.",
            "bot-message"
        );

        // Log error details in the browser console
        console.error("Chat API error:", error);

    } finally {

        // Enable the Send button again
        sendBtn.disabled = false;
    }
}


// Send message when button is clicked
sendBtn.addEventListener("click", sendMessage);


// Send message when Enter key is pressed
userInput.addEventListener("keypress", function(event) {

    if (event.key === "Enter") {
        sendMessage();
    }

});
