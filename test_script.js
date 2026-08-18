
    const sessionId = {{ session.id }};
    const wsProtocol = window.location.protocol === "https:" ? "wss://" : "ws://";
    const quizSocket = new WebSocket(wsProtocol + window.location.host + '/ws/quiz/session/' + sessionId + '/');

    let playerCount = {{ active_participants|length }};
    let timerInterval = null;

    quizSocket.onopen = function(e) {
        {% if session.status == 'live' %}
        document.getElementById('start-btn').style.display = 'none';
        const bgmContainer = document.getElementById('bgm-selector-container');
        if (bgmContainer) bgmContainer.style.display = 'none';
        const lobbyHeader = document.getElementById('lobby-header');
        if (lobbyHeader) lobbyHeader.style.display = 'none';
        
        {% if session.pacing_mode == 'student' %}
        const lbTab = document.getElementById('tab-leaderboard');
        if (lbTab) lbTab.click();
        {% else %}
        const viewTabs = document.getElementById('view-tabs');
        if (viewTabs) viewTabs.style.display = 'flex';
        quizSocket.send(JSON.stringify({'type': 'request_current_state'}));
        {% endif %}
        {% endif %}
    };

    quizSocket.onclose = function(e) {
        console.error('Chat socket closed unexpectedly');
        alert('Connection to server lost. The server might have restarted. Please refresh the page.');
    };

    quizSocket.onmessage = function(e) {
        const data = JSON.parse(e.data);
        console.log("Host received:", data);

        if (data.type === 'participant_joined') {
            const waitingMsg = document.getElementById('waiting-msg');
            if (waitingMsg) waitingMsg.remove();
            
            playerCount++;
            document.getElementById('player-count').innerText = playerCount;
            
            const playerBadge = document.createElement('div');
            playerBadge.className = 'player-chip';
            playerBadge.id = 'player-' + data.id;
            playerBadge.innerHTML = `${data.name} <span style="cursor: pointer; color: var(--danger); margin-left: 8px; font-weight: bold;" onclick="kickParticipant(${data.id})">✖</span>`;
            document.getElementById('players-list').appendChild(playerBadge);
        }
        else if (data.type === 'new_question') {
            document.getElementById('hot-seat-selection').style.display = 'none';
            {% if session.pacing_mode == 'teacher' %}
            showQuestion(data.question);
            {% endif %}
        }
        else if (data.type === 'select_hot_seat_target') {
            showHotSeatSelection(data.question, data.participants);
        }
        else if (data.type === 'leaderboard') {
            showLeaderboard(data.leaderboard);
        }
        else if (data.type === 'you_were_kicked') {
            // Remove the player from UI if we are the host
            const pId = data.participant_id;
            const badge = document.getElementById('player-' + pId);
            if (badge) badge.remove();
            
            const lbItem = document.getElementById('lb-player-' + pId);
            if (lbItem) lbItem.remove();
            
            playerCount = Math.max(0, playerCount - 1);
            document.getElementById('player-count').innerText = playerCount;
        }
        else if (data.type === 'quiz_ended' || data.type === 'quiz_end') {
            document.getElementById('live-screen').style.display = 'none';
            const nextBtn = document.getElementById('next-btn');
            if (nextBtn) nextBtn.style.display = 'none';
            document.getElementById('view-tabs').style.display = 'none';
            document.getElementById('end-btn').style.display = 'none';
            
            const player = document.getElementById('bgm-player');
            if (player) player.pause();

            alert("Quiz Ended! Click below to view the final report.");
            const reportBtn = document.createElement('a');
            reportBtn.href = "{% url 'live_quiz:session_report' session.id %}";
            reportBtn.style.textDecoration = 'none';
            reportBtn.innerHTML = '<button class="btn-submit" style="width: 100%; padding: 15px; font-size: 1.2rem; background: var(--success);">VIEW FINAL REPORT</button>';
            document.getElementById('control-panel').innerHTML = '';
            document.getElementById('control-panel').appendChild(reportBtn);
        }
    };

    function kickParticipant(participantId) {
        if (confirm("Are you sure you want to remove this participant?")) {
            quizSocket.send(JSON.stringify({
                'action': 'kick_participant',
                'participant_id': participantId
            }));
        }
    }

    document.getElementById('start-btn').addEventListener('click', function() {
        // Handle BGM
        const bgmSelect = document.getElementById('bgm-select');
        const bgmPlayer = document.getElementById('bgm-player');
        if (bgmSelect.value) {
            bgmPlayer.src = bgmSelect.value;
            bgmPlayer.play();
        }
        document.getElementById('bgm-selector-container').style.display = 'none';

        quizSocket.send(JSON.stringify({'type': 'start_quiz'}));
        this.style.display = 'none';
        document.getElementById('lobby-header').style.display = 'none';
        
        {% if session.pacing_mode == 'student' %}
        document.getElementById('tab-leaderboard').click();
        {% else %}
        document.getElementById('view-tabs').style.display = 'flex';
        {% endif %}
    });

    {% if session.pacing_mode == 'teacher' %}
    document.getElementById('next-btn').addEventListener('click', function() {
        quizSocket.send(JSON.stringify({'type': 'next_question'}));
        document.getElementById('tab-question').click(); // Switch to Question view
        this.style.display = 'none'; // Hide next until timer ends
    });

    document.getElementById('tab-question').addEventListener('click', function() {
        document.getElementById('live-screen').style.display = 'flex';
        document.getElementById('leaderboard-screen').style.display = 'none';
        this.className = 'btn-action';
        document.getElementById('tab-leaderboard').className = 'secondary';
    });
    {% endif %}

    document.getElementById('tab-leaderboard').addEventListener('click', function() {
        document.getElementById('live-screen').style.display = 'none';
        document.getElementById('leaderboard-screen').style.display = 'block';
        this.className = 'btn-action';
        const tabQuestion = document.getElementById('tab-question');
        if (tabQuestion) tabQuestion.className = 'secondary';
        quizSocket.send(JSON.stringify({'type': 'show_leaderboard'}));
        clearInterval(timerInterval);
    });

    document.getElementById('end-btn').addEventListener('click', function() {
        if (confirm("Are you sure you want to end the quiz?")) {
            quizSocket.send(JSON.stringify({'type': 'end_quiz'}));
            window.location.href = "{% url 'live_quiz:session_report' session.id %}";
        }
    });

    let currentTargetQuestion = null;

    function showHotSeatSelection(question, participants) {
        document.getElementById('live-screen').style.display = 'none';
        document.getElementById('leaderboard-screen').style.display = 'none';
        document.getElementById('hot-seat-selection').style.display = 'flex';
        document.getElementById('hot-seat-selection').style.flexDirection = 'column';
        
        currentTargetQuestion = question;

        const select = document.getElementById('hot-seat-target');
        select.innerHTML = '';
        participants.forEach(p => {
            select.innerHTML += `<option value="${p.id}">${p.name}</option>`;
        });
        
        if (participants.length === 0) {
            select.innerHTML = '<option value="">No participants joined</option>';
        }
    }

    document.getElementById('send-hot-seat-btn').addEventListener('click', function() {
        const targetId = document.getElementById('hot-seat-target').value;
        if (!targetId) {
            alert("Please select a participant");
            return;
        }
        
        quizSocket.send(JSON.stringify({
            'type': 'send_hot_seat_question',
            'target_participant_id': targetId,
            'question_id': currentTargetQuestion.id
        }));
    });

    function showQuestion(q) {
        document.getElementById('live-screen').style.display = 'flex';
        document.getElementById('live-screen').style.flexDirection = 'column';
        document.getElementById('leaderboard-screen').style.display = 'none';
        document.getElementById('next-btn').style.display = 'none';
        
        document.getElementById('tab-question').className = 'btn-action';
        document.getElementById('tab-leaderboard').className = 'secondary';

        document.getElementById('question-text').innerText = `Q${q.question_number}/${q.total_questions}: ${q.text}`;

        // Timeline logic for teacher-paced
        const timeline = document.getElementById('timeline-container');
        if (timeline) {
            timeline.innerHTML = '';
            for(let i=1; i<=q.total_questions; i++) {
                const circle = document.createElement('div');
                circle.innerText = i;
                circle.style.width = '35px';
                circle.style.height = '35px';
                circle.style.borderRadius = '50%';
                circle.style.display = 'flex';
                circle.style.alignItems = 'center';
                circle.style.justifyContent = 'center';
                circle.style.fontWeight = 'bold';
                
                if (i < q.question_number) {
                    circle.style.background = 'var(--success)';
                    circle.style.color = 'white';
                } else if (i === q.question_number) {
                    circle.style.background = 'var(--accent-primary)';
                    circle.style.color = 'white';
                    circle.style.boxShadow = '0 0 10px var(--accent-primary)';
                } else {
                    circle.style.background = 'transparent';
                    circle.style.border = '2px solid var(--glass-border)';
                    circle.style.color = 'var(--text-muted)';
                }
                timeline.appendChild(circle);
            }
        }
        
        // Handle Media
        const mediaContainer = document.getElementById('media-container');
        mediaContainer.innerHTML = '';
        if (q.media_url && q.media_type !== 'none') {
            mediaContainer.style.display = 'block';
            if (q.media_type === 'image') {
                mediaContainer.innerHTML = `<img src="${q.media_url}" style="max-height: 300px; max-width: 100%; border-radius: 12px; border: 1px solid var(--glass-border);">`;
            } else if (q.media_type === 'video') {
                mediaContainer.innerHTML = `<video src="${q.media_url}" controls autoplay style="max-height: 300px; max-width: 100%; border-radius: 12px;"></video>`;
            } else if (q.media_type === 'audio') {
                mediaContainer.innerHTML = `<audio src="${q.media_url}" controls autoplay style="width: 100%;"></audio>`;
            }
        } else {
            mediaContainer.style.display = 'none';
        }

        const optionsContainer = document.getElementById('options-container');
        optionsContainer.innerHTML = '';
        
        if (['MCQ', 'MULTI', 'TF'].includes(q.question_type)) {
            q.options.forEach((opt, index) => {
                const div = document.createElement('div');
                div.innerHTML = `<div class="kahoot-btn" style="pointer-events: none;">${opt.text}</div>`;
                optionsContainer.appendChild(div);
            });
        } else {
            optionsContainer.innerHTML = `<div style="grid-column: 1 / -1;"><div style="padding: 30px; text-align: center; color: var(--text-main); font-size: 1.5rem; background: rgba(255,255,255,0.05); border: 1px dashed var(--glass-border); border-radius: 12px;">Participants are typing their answers...</div></div>`;
        }

        startTimer(q.time_limit);
    }

    function startTimer(seconds) {
        let timeLeft = seconds;
        const timerBar = document.getElementById('timer-bar');
        timerBar.style.width = '100%';
        timerBar.innerText = timeLeft + 's';
        
        clearInterval(timerInterval);
        
        timerInterval = setInterval(() => {
            timeLeft--;
            const percentage = (timeLeft / seconds) * 100;
            timerBar.style.width = percentage + '%';
            timerBar.innerText = timeLeft + 's';
            
            if (timeLeft <= 0) {
                clearInterval(timerInterval);
                timerBar.innerText = "Time's up!";
                const nextBtn = document.getElementById('next-btn');
                if (nextBtn) nextBtn.style.display = 'block';
            }
        }, 1000);
    }

    function showLeaderboard(lb) {
        document.getElementById('live-screen').style.display = 'none';
        document.getElementById('leaderboard-screen').style.display = 'block';
        
        const list = document.getElementById('leaderboard-list');
        list.innerHTML = '';
        
        lb.forEach(player => {
            list.innerHTML += `<li id="lb-player-${player.id}" style="display: flex; justify-content: space-between; align-items: center; padding: 20px; border-bottom: 1px solid var(--glass-border); color: var(--text-main); font-size: 1.2rem;">
                <div>
                    ${player.name}
                    <span style="cursor: pointer; color: var(--danger); margin-left: 15px; font-weight: bold; font-size: 0.9rem; text-decoration: underline;" onclick="kickParticipant(${player.id})">Remove</span>
                </div>
                <span class="status" style="background: var(--accent-primary); color: white; padding: 6px 15px; font-size: 1.2rem;">${player.score}</span>
            </li>`;
        });
        
        const nextBtn = document.getElementById('next-btn');
        if (nextBtn) nextBtn.style.display = 'block';
    }
