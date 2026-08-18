
    const sessionId = 1;
    const participantId = 1;
    const wsProtocol = window.location.protocol === "https:" ? "wss://" : "ws://";
    const quizSocket = new WebSocket(wsProtocol + window.location.host + '/ws/quiz/session/' + sessionId + '/');

    let currentScore = 1;
    let timeLeft = 0;
    let timerInterval = null;
    let answered = false;
    let currentQuestionType = '';
    let currentQuestionId = null;
    let selectedMultiOptions = [];

    
    let strikes = 0;
    let isFullscreen = false;
    
    document.getElementById('waiting-msg-text').style.display = 'none';
    
    document.getElementById('go-fullscreen-btn').addEventListener('click', function() {
        document.documentElement.requestFullscreen().then(() => {
            document.getElementById('fullscreen-btn-container').style.display = 'none';
            document.getElementById('waiting-msg-text').style.display = 'block';
            isFullscreen = true;
        }).catch(err => {
            alert(`Error enabling fullscreen: ${err.message}`);
        });
    });

    document.addEventListener('fullscreenchange', () => {
        if (!document.fullscreenElement) {
            handleCheatingViolation("You exited fullscreen mode.");
        } else {
            isFullscreen = true;
        }
    });

    document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden' && isFullscreen) {
            handleCheatingViolation("You switched tabs or minimized the window.");
        }
    });

    window.onblur = function() {
        if (isFullscreen) {
            handleCheatingViolation("You clicked outside the quiz window.");
        }
    };

    function handleCheatingViolation(reason) {
        if (strikes >= 3) return;
        
        strikes++;
        const overlay = document.getElementById('cheating-overlay');
        const msg = document.getElementById('cheating-msg');
        const btn = document.getElementById('cheating-resume-btn');
        
        if (strikes >= 3) {
            msg.innerText = reason + "\n\nYou have reached 3 strikes. You are disqualified.";
            overlay.style.display = 'flex';
            btn.style.display = 'none';
            
            quizSocket.send(JSON.stringify({
                'type': 'end_quiz'
            }));
            
            setTimeout(() => {
                showEndScreen('disqualified');
                overlay.style.display = 'none';
            }, 2000);
        } else {
            msg.innerText = reason + `\n\nStrike ${strikes} of 3. Please return to the quiz immediately.`;
            overlay.style.display = 'flex';
        }
    }
    
    function resumeFromCheating() {
        document.documentElement.requestFullscreen().then(() => {
            document.getElementById('cheating-overlay').style.display = 'none';
        }).catch(err => {
            alert("You must enter fullscreen to continue.");
        });
    }
    

    quizSocket.onopen = function (e) {
        quizSocket.send(JSON.stringify({
            'type': 'participant_joined',
            'participant_id': participantId,
            'name': '1',
            'score': currentScore
        }));
        
        
        quizSocket.send(JSON.stringify({'type': 'request_current_state'}));
        
    };

    quizSocket.onclose = function(e) {
        console.error('Chat socket closed unexpectedly');
        alert('Connection to server lost. The server might have restarted. Please refresh the page.');
    };

    quizSocket.onmessage = function (e) {
        const data = JSON.parse(e.data);

        if (data.type === 'new_question') {
            showQuestion(data.question);
        }
        else if (data.type === 'hot_seat_active') {
            document.getElementById('question-screen').style.display = 'none';
            document.getElementById('end-screen').style.display = 'none';
            document.getElementById('waiting-screen').style.display = 'block';
            
            const waitingMsgText = document.getElementById('waiting-msg-text');
            if (waitingMsgText) {
                waitingMsgText.innerHTML = `
                    <div class="spinner" style="margin: 0 auto; border-top-color: #E21B3C;"></div>
                    <h4 style="color: var(--text-main); margin-top: 20px; margin-bottom: 30px; font-size: 1.5rem;">🔥 <span style="color: #E21B3C; font-weight: bold;">${data.target_name}</span> is currently answering in the Hot Seat.</h4>
                `;
            }
        }
        else if (data.type === 'answer_result') {
            showResult(data);
        }
        else if (data.type === 'answer_received') {
            showGenericConfirmation(data);
        }
        else if (data.type === 'quiz_ended' || data.type === 'quiz_end') {
            showEndScreen();
        }
        else if (data.type === 'you_were_kicked') {
            if (data.participant_id === participantId) {
                quizSocket.close();
                document.getElementById('waiting-screen').style.display = 'none';
                document.getElementById('question-screen').style.display = 'none';
                document.getElementById('end-screen').style.display = 'none';
                
                const kickedScreen = document.createElement('div');
                kickedScreen.style.padding = '40px 20px';
                kickedScreen.style.textAlign = 'center';
                kickedScreen.innerHTML = `
                    <h2 style="color: var(--danger); font-size: 2rem; margin-bottom: 20px;">Disconnected</h2>
                    <p style="color: var(--text-main); font-size: 1.2rem;">You have been removed from this session by the host.</p>
                `;
                document.querySelector('.mobile-quiz-container').appendChild(kickedScreen);
            }
        }
    };

    function showQuestion(q) {
        document.getElementById('waiting-screen').style.display = 'none';
        document.getElementById('question-screen').style.display = 'block';
        document.getElementById('feedback-msg').style.display = 'none';
        document.getElementById('submit-btn-container').style.display = 'none';
        document.getElementById('end-screen').style.display = 'none';
        
        document.getElementById('question-text').innerText = q.text;
        
        const mediaContainer = document.getElementById('media-container');
        mediaContainer.innerHTML = '';
        if (q.media_url && q.media_type !== 'none') {
            mediaContainer.style.display = 'block';
            if (q.media_type === 'image') {
                mediaContainer.innerHTML = `<img src="${q.media_url}" style="max-height: 200px; border-radius: 8px; max-width: 100%;">`;
            } else if (q.media_type === 'video') {
                mediaContainer.innerHTML = `<video src="${q.media_url}" controls autoplay muted style="max-height: 200px; max-width: 100%; border-radius: 8px;"></video>`;
            } else if (q.media_type === 'audio') {
                mediaContainer.innerHTML = `<audio src="${q.media_url}" controls autoplay style="width: 100%;"></audio>`;
            }
        } else {
            mediaContainer.style.display = 'none';
        }

        const optionsContainer = document.getElementById('options-container');
        optionsContainer.innerHTML = '';
        
        answered = false;
        currentQuestionType = q.question_type;
        currentQuestionId = q.id;
        selectedMultiOptions = [];
        
        if (q.question_type === 'MCQ' || q.question_type === 'TF') {
            q.options.forEach((opt, index) => {
                const div = document.createElement('div');
                div.innerHTML = `
                    <div class="kahoot-btn" data-option-id="${opt.id}"
                         onclick="toggleMCQOption(${opt.id}, this)">
                        ${opt.text}
                    </div>`;
                optionsContainer.appendChild(div);
            });
        } 
        else if (q.question_type === 'MULTI') {
            q.options.forEach((opt, index) => {
                const div = document.createElement('div');
                div.innerHTML = `
                    <div class="kahoot-btn" data-option-id="${opt.id}"
                         onclick="toggleMultiOption(${opt.id}, this)">
                        ${opt.text}
                    </div>`;
                optionsContainer.appendChild(div);
            });
        }
        else if (['WORD', 'TEXT', 'TABLE'].includes(q.question_type)) {
            const div = document.createElement('div');
            div.innerHTML = `<textarea id="text-answer-input" style="width: 100%; min-height: 120px; padding: 15px; font-size: 1.2rem; background: var(--bg-surface); border: 2px solid var(--glass-border); color: var(--text-main); border-radius: 12px; resize: vertical;" placeholder="Type your answer here..."></textarea>`;
            optionsContainer.appendChild(div);
        }
        else if (q.question_type === 'HINT') {
            const div = document.createElement('div');
            div.innerHTML = `
                <div id="hints-display-area" style="margin-bottom: 20px; text-align: left;"></div>
                <button id="reveal-hint-btn" class="btn-action" style="width: 100%; max-width: 300px; margin: 0 auto 20px auto; display: block; background: var(--accent-secondary);" onclick="revealNextHint()">Reveal Hint 1</button>
                <textarea id="text-answer-input" style="width: 100%; min-height: 120px; padding: 15px; font-size: 1.2rem; background: var(--bg-surface); border: 2px solid var(--glass-border); color: var(--text-main); border-radius: 12px; resize: vertical;" placeholder="Type your answer here..."></textarea>
            `;
            optionsContainer.appendChild(div);
            
            if (q.hints) {
                // Parse hints by comma or newline
                currentHintsArray = q.hints.split(/,|\n/).map(h => h.trim()).filter(h => h.length > 0);
            } else {
                currentHintsArray = [];
                document.getElementById('reveal-hint-btn').style.display = 'none';
            }
        }

        // Show the explicit submit button for all question types
        document.getElementById('submit-btn-container').style.display = 'block';
        const finalSubmit = document.getElementById('final-submit-btn');
        finalSubmit.onclick = submitAnswerGeneral;
        finalSubmit.style.opacity = '1';
        finalSubmit.style.pointerEvents = 'auto';

        startTimer(q.time_limit);
    }

    function startTimer(seconds) {
        timeLeft = seconds;
        document.getElementById('time-left').innerText = timeLeft;
        clearInterval(timerInterval);
        
        timerInterval = setInterval(() => {
            timeLeft--;
            document.getElementById('time-left').innerText = timeLeft;
            
            if (timeLeft <= 0) {
                clearInterval(timerInterval);
                if (!answered) {
                    const finalSubmit = document.getElementById('final-submit-btn');
                    if(finalSubmit) {
                        finalSubmit.click();
                    }
                }
            }
        }, 1000);
    }

    // Handlers
    function toggleMCQOption(optionId, element) {
        if (answered || timeLeft <= 0) return;
        
        // Deselect all others
        const btns = document.querySelectorAll('.kahoot-btn');
        btns.forEach(btn => btn.classList.remove('selected'));
        
        // Select this one
        element.classList.add('selected');
        selectedMultiOptions = [optionId];
    }

    function toggleMultiOption(optionId, element) {
        if (answered || timeLeft <= 0) return;
        
        const index = selectedMultiOptions.indexOf(optionId);
        if (index > -1) {
            selectedMultiOptions.splice(index, 1);
            element.classList.remove('selected');
        } else {
            selectedMultiOptions.push(optionId);
            element.classList.add('selected');
        }
    }

    let currentHintsArray = [];
    let hintsRevealed = 0;

    function revealNextHint() {
        if (hintsRevealed < currentHintsArray.length) {
            const hintText = currentHintsArray[hintsRevealed];
            hintsRevealed++;
            
            const displayArea = document.getElementById('hints-display-area');
            displayArea.innerHTML += `<div style="background: rgba(255,255,255,0.1); padding: 10px 15px; border-radius: 8px; border-left: 4px solid var(--accent-secondary); margin-bottom: 10px; color: var(--text-main);">
                <strong>Hint ${hintsRevealed}:</strong> ${hintText}
            </div>`;
            
            const btn = document.getElementById('reveal-hint-btn');
            if (hintsRevealed < currentHintsArray.length) {
                btn.innerText = `Reveal Hint ${hintsRevealed + 1}`;
            } else {
                btn.style.display = 'none';
            }
        }
    }

    function submitAnswerGeneral() {
        if (answered) return;
        answered = true;
        
        disableOptions();
        
        let answerData = [];
        if (['MCQ', 'TF', 'MULTI'].includes(currentQuestionType)) {
            answerData = selectedMultiOptions; // Will be empty array if nothing selected (timeout)
        } else {
            const inputEl = document.getElementById('text-answer-input');
            if (inputEl) {
                answerData = inputEl.value.trim();
                inputEl.disabled = true;
            }
        }
        
        sendAnswer(answerData);
    }

    function sendAnswer(answerData) {
        quizSocket.send(JSON.stringify({
            'type': 'submit_answer',
            'participant_id': participantId,
            'question_id': currentQuestionId,
            'answer_data': answerData,
            'time_left': timeLeft,
            'hints_used': hintsRevealed
        }));
    }

    function disableOptions() {
        const btns = document.querySelectorAll('.kahoot-btn');
        btns.forEach(btn => {
            btn.style.opacity = '0.6';
            btn.style.pointerEvents = 'none';
        });
        const submitBtn = document.getElementById('final-submit-btn');
        if (submitBtn) {
            submitBtn.style.opacity = '0.6';
            submitBtn.style.pointerEvents = 'none';
        }
    }

    function showResult(data) {
        const feedback = document.getElementById('feedback-msg');
        feedback.style.display = 'block';
        if (data.is_correct) {
            feedback.innerText = "✅ Correct!";
            feedback.style.color = "var(--success)";
        } else {
            feedback.innerText = "❌ Incorrect";
            feedback.style.color = "var(--danger)";
        }
        
        currentScore = data.new_score;
        document.getElementById('live-score').innerText = currentScore;
        
        if (data.correct_answers) {
            const btns = document.querySelectorAll('.kahoot-btn');
            btns.forEach(btn => {
                const optId = parseInt(btn.getAttribute('data-option-id'));
                if (data.correct_answers.includes(optId)) {
                    btn.style.border = "4px solid var(--success)";
                    btn.style.opacity = "1";
                }
            });
        }
        
        if (data.pacing_mode === 'student') {
            feedback.innerText += " Loading next question...";
        }
    }

    function showGenericConfirmation(data) {
        const feedback = document.getElementById('feedback-msg');
        feedback.style.display = 'block';
        feedback.innerText = "⏳ Answer recorded - Waiting for host...";
        feedback.style.color = "var(--text-main)";
        
        if (data.pacing_mode === 'student') {
            feedback.innerText = "⏳ Answer recorded - Loading next question...";
        }
    }

    function showEndScreen() {
        document.getElementById('question-screen').style.display = 'none';
        document.getElementById('waiting-screen').style.display = 'none';
        document.getElementById('end-screen').style.display = 'block';
        document.getElementById('final-score').innerText = currentScore;
    }
