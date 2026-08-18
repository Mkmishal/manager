import json
import asyncio
import time
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from .models import Quiz, Question, Option, QuizSession, Participant, ParticipantAnswer

class QuizConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.session_id = self.scope['url_route']['kwargs']['session_id']
        self.room_group_name = f'quiz_session_{self.session_id}'

        # Ensure participant context exists (unless it's the host, but the host also has session_id, wait, host doesn't have participant_id. Let's just check if they are authenticated as host or have participant_id)
        # Wait, if host connects, they are authenticated. If participant connects, they have participant_id in session.
        # Actually, let's just let them connect and we can identify them via participant_id when they submit answers.
        # The prompt says: "In the connect() method of the QuizConsumer, retrieve the participant ID from the session: participant_id = self.scope["session"].get("participant_id") ... Fetch the Participant object using this ID. If it doesn't exist, reject the WebSocket connection."
        # But wait, what if the Host connects? The Host won't have a participant ID in their session, they are the Host!
        # If I strictly reject everyone without `participant_id`, the Host won't be able to connect unless they are also a participant.
        # So I should check: if not self.scope["user"].is_authenticated and not participant_id, then reject.
        # Let's write a helper to check if valid participant or host.
        
        is_host = await self.check_is_host()
        participant_id = self.scope["session"].get("participant_id")
        is_participant = False
        if participant_id:
            is_participant = await self.check_participant_exists(participant_id)
            
        if not is_host and not is_participant:
            await self.close()
            return

        # Join room group
        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        
        # Join personal group if participant
        if participant_id and is_participant:
            self.participant_group_name = f'participant_{participant_id}'
            await self.channel_layer.group_add(
                self.participant_group_name,
                self.channel_name
            )
        else:
            self.participant_group_name = None
            
        await self.accept()

    @database_sync_to_async
    def check_is_host(self):
        if self.scope["user"].is_authenticated:
            return QuizSession.objects.filter(id=self.session_id, host=self.scope["user"]).exists()
        return False

    @database_sync_to_async
    def check_participant_exists(self, participant_id):
        return Participant.objects.filter(id=participant_id, session_id=self.session_id, is_removed=False).exists()

    async def disconnect(self, close_code):
        # Leave room group
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )
        # Leave personal group
        if hasattr(self, 'participant_group_name') and self.participant_group_name:
            await self.channel_layer.group_discard(
                self.participant_group_name,
                self.channel_name
            )

    # Receive message from WebSocket
    async def receive(self, text_data):
        data = json.loads(text_data)
        event_type = data.get('type')

        if event_type == 'participant_joined':
            participant_id = data.get('participant_id')
            participant_name = data.get('name')
            participant_score = data.get('score', 0)
            avatar = data.get('avatar', '🎮')
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'broadcast_participant_joined',
                    'id': participant_id,
                    'name': participant_name,
                    'score': participant_score,
                    'avatar': avatar
                }
            )
            
        elif event_type in ['start_quiz', 'next_question']:
            if event_type == 'start_quiz':
                await self.update_session_status('live')
                index = 0
            else:
                index = await self.increment_question_index()
                
            question_data = await self.get_question_data(index)
            
            if question_data:
                # Add absolute timer payload for teacher-paced or strict timings
                duration = question_data.get('time_limit', 30)
                end_time_ms = int(time.time() * 1000) + (duration * 1000)
                question_data['end_time_ms'] = end_time_ms
                question_data['duration'] = duration
                
                if question_data.get('is_targeted_individual'):
                    # Send only to the host
                    participants = await self.get_active_participants()
                    await self.send(text_data=json.dumps({
                        'type': 'select_hot_seat_target',
                        'question': question_data,
                        'participants': participants
                    }))
                else:
                    await self.channel_layer.group_send(
                        self.room_group_name,
                        {
                            'type': 'broadcast_question',
                            'question_index': index,
                            'question': question_data
                        }
                    )
                    
                    # For student-paced quizzes, also broadcast the initial leaderboard to projector/host
                    session = await database_sync_to_async(QuizSession.objects.get)(id=self.session_id)
                    if session.pacing_mode == 'student':
                        leaderboard_data = await self.get_leaderboard()
                        await self.channel_layer.group_send(
                            self.room_group_name,
                            {
                                'type': 'broadcast_leaderboard',
                                'leaderboard': leaderboard_data
                            }
                        )
            else:
                if event_type == 'next_question':
                    await self.update_session_status('finished')
                    leaderboard_data = await self.get_leaderboard()
                    await self.channel_layer.group_send(
                        self.room_group_name,
                        {
                            'type': 'broadcast_quiz_end',
                            'leaderboard': leaderboard_data
                        }
                    )
                    
        elif event_type == 'end_round':
            round_number = data.get('round_number')
            leaderboard_data = await self.get_leaderboard()
            round_stats = await self.get_round_stats(round_number)
            
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'broadcast_round_ended',
                    'round_number': round_number,
                    'leaderboard': leaderboard_data,
                    'stats': round_stats
                }
            )
                    
        elif event_type == 'request_current_state':
            participant_id = self.scope["session"].get("participant_id")
            session = await database_sync_to_async(QuizSession.objects.get)(id=self.session_id)
            if session.status == 'live':
                if session.pacing_mode == 'student':
                    if participant_id:
                        participant = await database_sync_to_async(Participant.objects.get)(id=participant_id)
                        index = participant.current_question_index
                        question_data = await self.get_question_data(index, participant_id)
                        if question_data:
                            duration = question_data.get('time_limit', 30)
                            end_time_ms = int(time.time() * 1000) + (duration * 1000)
                            question_data['end_time_ms'] = end_time_ms
                            question_data['duration'] = duration
                            await self.send(text_data=json.dumps({
                                'type': 'new_question',
                                'question': question_data
                            }))
                    else:
                        # Host / Projector requesting state in student mode -> Send leaderboard
                        leaderboard_data = await self.get_leaderboard()
                        await self.send(text_data=json.dumps({
                            'type': 'leaderboard',
                            'leaderboard': leaderboard_data
                        }))
                else:
                    index = session.current_question_index
                    question_data = await self.get_question_data(index, participant_id)
                    if question_data:
                        duration = question_data.get('time_limit', 30)
                        end_time_ms = int(time.time() * 1000) + (duration * 1000)
                        question_data['end_time_ms'] = end_time_ms
                        question_data['duration'] = duration
                        await self.send(text_data=json.dumps({
                            'type': 'new_question',
                            'question': question_data
                        }))
                    
        elif event_type == 'send_hot_seat_question':
            target_id = data.get('target_participant_id')
            question_id = data.get('question_id')
            
            # Broadcast hot seat active to everyone
            target_name = await self.get_participant_name(target_id)
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'broadcast_hot_seat_active',
                    'target_name': target_name
                }
            )
            
            # Send question directly to the targeted participant
            index = await self.get_question_index()
            question_data = await self.get_question_data(index)
            
            # Send to host
            duration = question_data.get('time_limit', 30)
            end_time_ms = int(time.time() * 1000) + (duration * 1000)
            question_data['end_time_ms'] = end_time_ms
            question_data['duration'] = duration
            
            await self.send(text_data=json.dumps({
                'type': 'new_question',
                'question': question_data
            }))
            
            # Send to targeted participant via personal group
            await self.channel_layer.group_send(
                f'participant_{target_id}',
                {
                    'type': 'broadcast_question',
                    'question': question_data
                }
            )

        elif event_type == 'end_quiz':
            if await self.check_is_host():
                await self.update_session_status('finished')
                leaderboard_data = await self.get_leaderboard()
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_quiz_end',
                        'leaderboard': leaderboard_data
                    }
                )
            else:
                # Participant disqualified
                await self.send(text_data=json.dumps({
                    'type': 'quiz_ended',
                    'reason': 'disqualified'
                }))
                await self.close()

        elif data.get('action') == 'toggle_mute' or event_type == 'toggle_mute':
            if await self.check_is_host():
                mute_state = data.get('mute_state', False)
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_audio_control',
                        'mute_state': mute_state
                    }
                )

        elif data.get('action') == 'lock_room' or event_type == 'lock_room':
            if await self.check_is_host():
                is_locked = await self.toggle_session_lock()
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_room_locked',
                        'is_locked': is_locked
                    }
                )

        elif event_type == 'kick_participant' or data.get('action') == 'kick_participant':
            if await self.check_is_host():
                target_participant_id = data.get('participant_id')
                if target_participant_id:
                    await self.mark_participant_removed(target_participant_id)
                    await self.channel_layer.group_send(
                        self.room_group_name,
                        {
                            'type': 'broadcast_kick',
                            'participant_id': target_participant_id
                        }
                    )
                    
        elif event_type == 'grade_submission':
            if await self.check_is_host():
                answer_id = data.get('answer_id')
                points = data.get('points')
                await self.save_manual_grade(answer_id, points)
                leaderboard_data = await self.get_leaderboard()
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_leaderboard',
                        'leaderboard': leaderboard_data
                    }
                )

        elif event_type == 'submit_answer':
            participant_id = data.get('participant_id')
            # Fallback to session participant_id if not sent correctly
            if not participant_id:
                participant_id = self.scope["session"].get("participant_id")
                
            question_id = data.get('question_id')
            answer_data = data.get('answer_data') # Can be list of option IDs or string
            time_left = data.get('time_left', 0)
            hints_used = data.get('hints_used', 0)
            
            # Check answer and update score
            is_correct, new_score, pacing_mode, correct_answers, show_answers, manual_grading_info, is_duplicate = await self.process_answer(participant_id, question_id, answer_data, time_left, hints_used)
            
            if is_duplicate:
                return # Ignore duplicate submissions entirely
            
            if show_answers == 'after_question':
                # Send private confirmation with results
                await self.send(text_data=json.dumps({
                    'type': 'answer_result',
                    'is_correct': is_correct,
                    'new_score': new_score,
                    'correct_answers': correct_answers,
                    'pacing_mode': pacing_mode
                }))
            else:
                # Send generic confirmation
                await self.send(text_data=json.dumps({
                    'type': 'answer_received',
                    'message': 'Answer submitted successfully.',
                    'pacing_mode': pacing_mode
                }))
                
            if manual_grading_info:
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_new_manual_answer',
                        'manual_grading_info': manual_grading_info
                    }
                )

            if pacing_mode == 'student':
                # Increment index and fetch next question for this participant only
                new_index = await self.increment_participant_index(participant_id)
                next_question = await self.get_question_data(new_index, participant_id)
                
                # Broadcast updated leaderboard to group so projector & host see real-time progress
                leaderboard_data = await self.get_leaderboard()
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_leaderboard',
                        'leaderboard': leaderboard_data
                    }
                )
                
                if next_question:
                    # Give participant 2 seconds to view result feedback on screen
                    await asyncio.sleep(2)
                    duration = next_question.get('time_limit', 30)
                    end_time_ms = int(time.time() * 1000) + (duration * 1000)
                    next_question['end_time_ms'] = end_time_ms
                    next_question['duration'] = duration
                    
                    await self.send(text_data=json.dumps({
                        'type': 'new_question',
                        'question': next_question
                    }))
                else:
                    await asyncio.sleep(2)
                    await self.send(text_data=json.dumps({
                        'type': 'quiz_ended'
                    }))
            else:
                # Teacher-paced: broadcast updated leaderboard
                leaderboard_data = await self.get_leaderboard()
                await self.channel_layer.group_send(
                    self.room_group_name,
                    {
                        'type': 'broadcast_leaderboard',
                        'leaderboard': leaderboard_data
                    }
                )
            
        elif event_type == 'show_leaderboard':
            leaderboard_data = await self.get_leaderboard()
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    'type': 'broadcast_leaderboard',
                    'leaderboard': leaderboard_data
                }
            )

    # Broadcast handlers
    async def broadcast_participant_joined(self, event):
        await self.send(text_data=json.dumps({
            'type': 'participant_joined',
            'id': event.get('id'),
            'name': event['name'],
            'score': event['score'],
            'avatar': event.get('avatar', '🎮')
        }))

    async def broadcast_round_ended(self, event):
        await self.send(text_data=json.dumps({
            'type': 'round_ended',
            'round_number': event['round_number'],
            'leaderboard': event['leaderboard'],
            'stats': event['stats']
        }))

    async def broadcast_question(self, event):
        participant_id = self.scope["session"].get("participant_id")
        
        if participant_id and 'question_index' in event:
            question_data = await self.get_question_data(event['question_index'], participant_id)
        else:
            question_data = event['question']
            
        if question_data:
            if 'question' in event and isinstance(event['question'], dict):
                question_data['end_time_ms'] = event['question'].get('end_time_ms', int(time.time() * 1000) + (question_data.get('time_limit', 30) * 1000))
                question_data['duration'] = event['question'].get('duration', question_data.get('time_limit', 30))
            elif 'end_time_ms' not in question_data:
                duration = question_data.get('time_limit', 30)
                question_data['duration'] = duration
                question_data['end_time_ms'] = int(time.time() * 1000) + (duration * 1000)

        await self.send(text_data=json.dumps({
            'type': 'new_question',
            'question': question_data
        }))

    async def broadcast_quiz_end(self, event):
        await self.send(text_data=json.dumps({
            'type': 'quiz_ended',
            'leaderboard': event.get('leaderboard', [])
        }))

    async def broadcast_hot_seat_active(self, event):
        await self.send(text_data=json.dumps({
            'type': 'hot_seat_active',
            'target_name': event['target_name']
        }))

    async def broadcast_leaderboard(self, event):
        await self.send(text_data=json.dumps({
            'type': 'leaderboard',
            'leaderboard': event['leaderboard']
        }))

    async def broadcast_new_manual_answer(self, event):
        payload = event['manual_grading_info']
        payload['type'] = 'new_manual_answer'
        await self.send(text_data=json.dumps(payload))

    async def broadcast_audio_control(self, event):
        await self.send(text_data=json.dumps({
            'type': 'audio_control',
            'mute_state': event['mute_state']
        }))

    async def broadcast_room_locked(self, event):
        await self.send(text_data=json.dumps({
            'type': 'room_locked',
            'is_locked': event['is_locked']
        }))

    # Database Helpers
    @database_sync_to_async
    def update_session_status(self, status):
        QuizSession.objects.filter(id=self.session_id).update(status=status)

    @database_sync_to_async
    def get_question_data(self, index, participant_id=None):
        try:
            import random
            session = QuizSession.objects.select_related('quiz').get(id=self.session_id)
            
            questions_list = list(session.quiz.questions.all().order_by('id'))
            if session.shuffle_questions:
                seed = f"{session.id}_{participant_id}" if participant_id else session.id
                r_q = random.Random(seed)
                r_q.shuffle(questions_list)
                
            question = questions_list[index]
            
            options = []
            if question.question_type in ['MCQ', 'MULTI', 'TF']:
                options = [{'id': opt.id, 'text': opt.text} for opt in question.options.all().order_by('id')]
                if session.shuffle_options:
                    seed_opt = f"{session.id}_{question.id}_{participant_id}" if participant_id else f"{session.id}_{question.id}"
                    r_o = random.Random(seed_opt)
                    r_o.shuffle(options)
                
            media_url = question.media_file.url if question.media_file else None

            next_round_number = None
            if index + 1 < len(questions_list):
                next_round_number = questions_list[index + 1].round_number

            return {
                'id': question.id,
                'text': question.text,
                'question_type': question.question_type,
                'media_url': media_url,
                'media_type': question.media_type,
                'time_limit': question.time_limit_seconds,
                'options': options,
                'is_targeted_individual': question.is_targeted_individual,
                'hints': question.hints,
                'question_number': index + 1,
                'total_questions': session.quiz.questions.count(),
                'round_number': question.round_number,
                'next_round_number': next_round_number
            }
        except IndexError:
            return None
        except QuizSession.DoesNotExist:
            return None

    @database_sync_to_async
    def get_question_index(self):
        session = QuizSession.objects.get(id=self.session_id)
        return session.current_question_index

    @database_sync_to_async
    def get_active_participants(self):
        participants = Participant.objects.filter(session_id=self.session_id, is_removed=False).order_by('display_name')
        return [{'id': p.id, 'name': p.display_name} for p in participants]

    @database_sync_to_async
    def get_participant_name(self, participant_id):
        return Participant.objects.get(id=participant_id).display_name

    @database_sync_to_async
    def increment_question_index(self):
        session = QuizSession.objects.get(id=self.session_id)
        session.current_question_index += 1
        session.save()
        return session.current_question_index

    @database_sync_to_async
    def increment_participant_index(self, participant_id):
        participant = Participant.objects.get(id=participant_id)
        participant.current_question_index += 1
        participant.save()
        return participant.current_question_index

    @database_sync_to_async
    def process_answer(self, participant_id, question_id, answer_data, time_left, hints_used=0):
        try:
            participant = Participant.objects.get(id=participant_id)
            question = Question.objects.get(id=question_id)
            session = QuizSession.objects.select_related('quiz').get(id=self.session_id)
            quiz = session.quiz
            
            # Check if answer already exists
            if ParticipantAnswer.objects.filter(participant=participant, question=question).exists():
                return False, participant.total_score, session.pacing_mode, None, session.show_answers, None, True
            
            answer_obj = ParticipantAnswer.objects.create(
                participant=participant,
                question=question
            )
            
            is_correct = False
            points = 0
            correct_answer_data = None
            manual_grading_info = None
            is_duplicate = False
            
            if question.question_type in ['MCQ', 'MULTI', 'TF']:
                selected_options = Option.objects.filter(id__in=answer_data, question=question)
                answer_obj.selected_options.set(selected_options)
                
                correct_options = question.options.filter(is_correct=True)
                correct_options_ids = set(correct_options.values_list('id', flat=True))
                selected_ids = set(selected_options.values_list('id', flat=True))
                
                if session.show_answers == 'after_question':
                    correct_answer_data = list(correct_options_ids)
                
                if correct_options_ids == selected_ids and len(correct_options_ids) > 0:
                    is_correct = True
                    points = question.points + (time_left * 10)
                else:
                    is_correct = False
                    points = -question.negative_points
                    
            elif question.question_type in ['WORD', 'TEXT', 'TABLE', 'HINT']:
                answer_obj.text_answer = str(answer_data)
                answer_obj.hints_used = hints_used
                is_correct = None
                points = 0
                manual_grading_info = {
                    'participant_name': participant.display_name,
                    'question_text': question.text,
                    'answer_text': answer_obj.text_answer,
                    'answer_id': answer_obj.id,
                    'hints_used': hints_used,
                    'max_points': question.points
                }
            
            answer_obj.points_awarded = points
            answer_obj.save()
            
            # Recalculate participant score
            total = sum(ans.points_awarded for ans in participant.answers.all())
            participant.total_score = total
            participant.save()
                
            return is_correct, participant.total_score, session.pacing_mode, correct_answer_data, session.show_answers, manual_grading_info, is_duplicate
        except (Participant.DoesNotExist, Question.DoesNotExist, QuizSession.DoesNotExist):
            return False, 0, 'teacher', None, 'after_question', None, False

    @database_sync_to_async
    def save_manual_grade(self, answer_id, points):
        try:
            answer = ParticipantAnswer.objects.get(id=answer_id)
            answer.points_awarded = int(points)
            answer.save()
            participant = answer.participant
            total = sum(ans.points_awarded or 0 for ans in participant.answers.all())
            participant.total_score = total
            participant.save()
        except ParticipantAnswer.DoesNotExist:
            pass

    async def update_leaderboard(self, event):
        # Triggered by Live Grading Desk via group_send
        leaderboard_data = await self.get_leaderboard()
        await self.send(text_data=json.dumps({
            'type': 'leaderboard',
            'leaderboard': leaderboard_data
        }))

    @database_sync_to_async
    def get_leaderboard(self):
        from django.db.models import Count, Sum
        
        session = QuizSession.objects.select_related('quiz').get(id=self.session_id)
        total_q = session.quiz.questions.count() if session.quiz else 0
        max_score_agg = session.quiz.questions.aggregate(total_points=Sum('points')) if session.quiz else {'total_points': 0}
        max_score = max_score_agg['total_points'] or 1
        
        participants = Participant.objects.filter(
            session_id=self.session_id, is_removed=False
        ).annotate(
            completed_count=Count('answers')
        ).order_by('-total_score')[:10]
        
        return [{
            'id': p.id, 
            'name': p.display_name, 
            'score': p.total_score,
            'completed': p.completed_count,
            'total': total_q,
            'max_score': max_score
        } for p in participants]

    @database_sync_to_async
    def get_round_stats(self, round_number):
        session = QuizSession.objects.select_related('quiz').get(id=self.session_id)
        questions = Question.objects.filter(quiz=session.quiz, round_number=round_number)
        answers = ParticipantAnswer.objects.filter(participant__session=session, question__in=questions)
        
        total_answers = answers.count()
        correct_answers = answers.filter(points_awarded__gt=0).count()
        accuracy = f"{int((correct_answers / total_answers) * 100)}%" if total_answers > 0 else "0%"
        
        fastest = 'N/A'
        if total_answers > 0:
            from django.db.models import Sum
            mvp = answers.values('participant__display_name').annotate(r_score=Sum('points_awarded')).order_by('-r_score').first()
            if mvp:
                fastest = mvp['participant__display_name']
                
        return {'accuracy': accuracy, 'fastest': fastest}

    @database_sync_to_async
    def mark_participant_removed(self, participant_id):
        Participant.objects.filter(id=participant_id, session_id=self.session_id).update(is_removed=True)

    @database_sync_to_async
    def toggle_session_lock(self):
        session = QuizSession.objects.get(id=self.session_id)
        session.is_locked = not session.is_locked
        session.save(update_fields=['is_locked'])
        return session.is_locked

    async def broadcast_kick(self, event):
        await self.send(text_data=json.dumps({
            'type': 'you_were_kicked',
            'participant_id': event['participant_id']
        }))
