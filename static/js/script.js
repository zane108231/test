const messageModeRadios = document.querySelectorAll('input[name="messageMode"]');
const sendModeRadios = document.querySelectorAll('input[name="sendMode"]');
const manualMessageGroup = document.getElementById('manualMessageGroup');
const randomModeInfo = document.getElementById('randomModeInfo');
const amountGroup = document.getElementById('amountGroup');
const durationGroup = document.getElementById('durationGroup');
const questionInput = document.getElementById('question');
const countInput = document.getElementById('count');
const durationInput = document.getElementById('duration');

function getSelectedMessageMode() {
    return document.querySelector('input[name="messageMode"]:checked').value;
}

function getSelectedSendMode() {
    return document.querySelector('input[name="sendMode"]:checked').value;
}

function updateMessageModeUI() {
    const isRandom = getSelectedMessageMode() === 'random';
    manualMessageGroup.style.display = isRandom ? 'none' : 'block';
    randomModeInfo.style.display = isRandom ? 'block' : 'none';
    questionInput.required = !isRandom;
}

function updateSendModeUI() {
    const isDuration = getSelectedSendMode() === 'duration';
    amountGroup.style.display = isDuration ? 'none' : 'block';
    durationGroup.style.display = isDuration ? 'block' : 'none';
    countInput.required = !isDuration;
    durationInput.required = isDuration;
}

messageModeRadios.forEach(radio => radio.addEventListener('change', updateMessageModeUI));
sendModeRadios.forEach(radio => radio.addEventListener('change', updateSendModeUI));

async function loadRandomMessageInfo() {
    const countEl = document.getElementById('messagePoolCount');
    try {
        const response = await fetch('/ngl-messages-info');
        const data = await response.json();
        if (data.error) {
            countEl.textContent = '0';
            return;
        }
        countEl.textContent = data.count;
    } catch (error) {
        countEl.textContent = '0';
    }
}

loadRandomMessageInfo();
updateMessageModeUI();
updateSendModeUI();

document.getElementById('username').addEventListener('blur', function() {
    const username = this.value.trim();
    if (username) {
        verifyUsername(username);
    }
});

async function verifyUsername(username) {
    const usernameInput = document.getElementById('username');
    const submitBtn = document.getElementById('submitBtn');
    const progressText = document.getElementById('progressText');

    progressText.textContent = 'VERIFYING USERNAME...';
    progressText.style.color = 'var(--text-secondary)';
    usernameInput.classList.add('verifying');

    try {
        const response = await fetch('/check-username', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: `username=${encodeURIComponent(username)}`
        });

        const data = await response.json();

        if (data.error) {
            throw new Error(data.error);
        }

        usernameInput.classList.remove('error');
        usernameInput.classList.add('success');
        progressText.textContent = `VALID USER: ${data.display_name || data.username}`;
        progressText.style.color = 'var(--neon-blue)';
        submitBtn.disabled = false;

        usernameInput.style.boxShadow = '0 0 10px var(--neon-blue)';
        setTimeout(() => {
            usernameInput.style.boxShadow = '';
        }, 2000);

    } catch (error) {
        usernameInput.classList.remove('success');
        usernameInput.classList.add('error');
        progressText.textContent = `ERROR: ${error.message}`;
        progressText.style.color = 'var(--neon-pink)';
        submitBtn.disabled = true;

        usernameInput.style.animation = 'error-shake 0.5s ease';
        setTimeout(() => {
            usernameInput.style.animation = '';
        }, 500);
    } finally {
        usernameInput.classList.remove('verifying');
    }
}

document.getElementById('messageForm').addEventListener('submit', async function(e) {
    e.preventDefault();

    const username = document.getElementById('username').value.trim();
    const question = questionInput.value.trim();
    const isRandom = getSelectedMessageMode() === 'random';
    const isDuration = getSelectedSendMode() === 'duration';
    const count = parseInt(countInput.value, 10);
    const duration = parseInt(durationInput.value, 10);
    const resultsContainer = document.getElementById('resultsContainer');
    const progressText = document.getElementById('progressText');

    if (!username) {
        progressText.textContent = 'ERROR: Username is required';
        progressText.style.color = 'var(--neon-pink)';
        return;
    }

    if (!isRandom && !question) {
        progressText.textContent = 'ERROR: Enter a message or use random mode';
        progressText.style.color = 'var(--neon-pink)';
        return;
    }

    if (isDuration) {
        if (!duration || duration < 1) {
            progressText.textContent = 'ERROR: Duration must be at least 1 second';
            progressText.style.color = 'var(--neon-pink)';
            return;
        }
    } else if (!count || count < 1) {
        progressText.textContent = 'ERROR: Count must be at least 1';
        progressText.style.color = 'var(--neon-pink)';
        return;
    }

    try {
        progressText.textContent = 'FINAL USER VERIFICATION...';
        const verifyResponse = await fetch('/check-username', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/x-www-form-urlencoded',
            },
            body: `username=${encodeURIComponent(username)}`
        });

        const verifyData = await verifyResponse.json();
        if (verifyData.error) {
            throw new Error(verifyData.error);
        }

        startMessageSending({
            username,
            question,
            isRandom,
            isDuration,
            count,
            duration
        });

    } catch (error) {
        progressText.textContent = `ERROR: ${error.message}`;
        progressText.style.color = 'var(--neon-pink)';

        const errorItem = document.createElement('div');
        errorItem.className = 'cyber-log-entry error';
        errorItem.textContent = `Cannot send: ${error.message}`;
        resultsContainer.appendChild(errorItem);
    }
});

function buildStreamUrl(options) {
    const params = new URLSearchParams();
    params.set('username', options.username);

    if (options.isRandom) {
        params.set('random', 'true');
    } else {
        params.set('question', options.question);
    }

    if (options.isDuration) {
        params.set('duration', String(options.duration));
    } else {
        params.set('count', String(options.count));
    }

    return `/send-stream?${params.toString()}`;
}

function startMessageSending(options) {
    const submitBtn = document.getElementById('submitBtn');
    const resultsContainer = document.getElementById('resultsContainer');
    const progressBar = document.getElementById('progress');
    const progressText = document.getElementById('progressText');

    resultsContainer.innerHTML = '';
    progressBar.style.width = '0%';
    progressText.textContent = 'Initializing transmission...';
    progressText.style.color = 'var(--text-secondary)';

    submitBtn.disabled = true;
    submitBtn.querySelector('.cyber-button-text').textContent = 'TRANSMITTING...';

    const eventSource = new EventSource(buildStreamUrl(options));
    let successCount = 0;

    eventSource.onmessage = function(event) {
        const data = JSON.parse(event.data);

        if (data.type === 'progress') {
            progressBar.style.width = `${(data.count / data.total) * 100}%`;

            if (data.mode === 'duration') {
                progressText.textContent = `Sending... ${data.sent} sent (${data.count}/${data.total}s)`;
            } else {
                progressText.textContent = `Sending ${data.count}/${data.total}`;
            }

            if (data.status === 'error') {
                const resultItem = document.createElement('div');
                resultItem.className = 'cyber-log-entry error';
                resultItem.textContent = data.message;
                resultsContainer.appendChild(resultItem);
            }

            if (data.status === 'success') {
                successCount = data.success;

                if (options.isRandom && data.message_text) {
                    const resultItem = document.createElement('div');
                    resultItem.className = 'cyber-log-entry success-msg';
                    let label = `#${data.sent}: ${data.message_text}`;
                    if (data.remaining_unique !== undefined) {
                        label += ` (${data.remaining_unique} unique left)`;
                    }
                    resultItem.textContent = label;
                    resultsContainer.appendChild(resultItem);
                    resultsContainer.scrollTop = resultsContainer.scrollHeight;
                }
            }
        } else if (data.type === 'complete') {
            const summaryDiv = document.createElement('div');

            if (successCount === data.total) {
                summaryDiv.className = 'cyber-summary success';
                progressText.style.color = 'var(--neon-blue)';
            } else if (successCount === 0) {
                summaryDiv.className = 'cyber-summary error';
                progressText.style.color = 'var(--neon-pink)';
            } else {
                summaryDiv.className = 'cyber-summary partial';
                progressText.style.color = 'var(--neon-purple)';
            }

            summaryDiv.textContent = `TRANSMISSION COMPLETE: ${successCount}/${data.total} SUCCESSFUL`;
            resultsContainer.appendChild(summaryDiv);

            progressText.textContent = successCount === data.total ?
                'Transmission successful' :
                `Completed with ${data.total - successCount} failures`;

            eventSource.close();
            submitBtn.disabled = false;
            submitBtn.querySelector('.cyber-button-text').textContent = 'SEND MESSAGES';
        }
    };

    eventSource.onerror = function() {
        const errorItem = document.createElement('div');
        errorItem.className = 'cyber-log-entry error';
        errorItem.textContent = 'Connection terminated unexpectedly';
        resultsContainer.appendChild(errorItem);

        submitBtn.disabled = false;
        submitBtn.querySelector('.cyber-button-text').textContent = 'RETRY TRANSMISSION';
        eventSource.close();
    };
}
