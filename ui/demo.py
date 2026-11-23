"""Explicitly labelled offline walkthrough, using the repository's sample course."""
import json
from pathlib import Path

from coursepilot.llm import ScriptedLLM
from coursepilot.models import MaterialChunk
from coursepilot.parsing import ParseReport
from coursepilot.policy import HistoryRulePolicy, HybridAgentPolicy, RuleBasedPolicy
from coursepilot.retrieval import RetrievalIndex
from coursepilot.workflow import QuizController


PROBE = {'prompt': 'Which behaviour belongs to a learning rate that is too LARGE (not too small)?',
         'options': ['The updates overshoot the minimum and can diverge', 'Training converges, but very slowly',
                     'The gradient becomes exactly zero', 'The validation set is ignored'],
         'correct_option': 'A', 'trap_option': 'B', 'source_chunk_ids': ['L1_p4'],
         'explanation': 'Too large overshoots; too small crawls.'}


def create_demo(strategy="Agent"):
    data = json.loads((Path(__file__).resolve().parent.parent / 'eval' / 'fixtures' / 'fixture_course.json').read_text())
    chunks = [MaterialChunk.from_dict(c) for c in data['chunks']]

    def respond(purpose, system, user):
        topic = user.splitlines()[0].removeprefix('Topic: ')
        if purpose == 'question:diagnostic' and 'tell the asked concept apart' in user:
            return {'questions': [{
                'prompt': 'Which behaviour belongs to a learning rate that is too LARGE (not too small)?',
                'options': ['The updates overshoot the minimum and can diverge', 'Training converges, but very slowly',
                            'The gradient becomes exactly zero', 'The validation set is ignored'],
                'correct_option': 'A', 'trap_option': 'B', 'source_chunk_ids': ['L1_p4'],
                'explanation': 'Too large overshoots; too small crawls.'}]}
        if purpose == 'explain' and 'contrast the asked concept' in user:
            return {'explanation': 'Both are about the step size. Too large: each step jumps past the minimum, so the '
                                   'loss can oscillate or diverge. Too small: every step is tiny, so training is stable '
                                   'but converges very slowly. Slow convergence points to a step that is too small.',
                    'source_chunk_ids': ['L1_p4'], 'supported': True}
        if purpose.startswith('question:'):
            avoided = user.split('Do not repeat these existing questions:\n', 1)[-1].split('<lecture_material>', 1)[0]
            candidates = [q for q in data['questions'] if q['topic'] == topic and q['prompt'] not in avoided]
            return {'questions': candidates[:1]}
        if purpose == 'explain':
            q = next((q for q in data['questions'] if q['prompt'] in user), None)
            return {'explanation': q['explanation'] if q else 'Review the cited course material.',
                    'source_chunk_ids': q['source_chunk_ids'] if q else [], 'supported': bool(q)}
        # This walkthrough illustrates the interface, not model performance. One scripted confusion shows the
        # agent's hypothesis-testing loop: "convergence becomes very slow" is what a too-SMALL learning rate does.
        if purpose == 'misconception_check':
            chose = user.split('Student chose: ', 1)[-1][:1]
            plain = user.replace('<item>', '').replace('</item>', '')   # untrusted-text markers
            slow = any(line.startswith(f'{chose}. Convergence becomes very slow') for line in plain.splitlines())
            if slow:
                return {'verdict': 'confusion', 'confused_with': 'a learning rate that is too small',
                        'evidence_chunk_ids': ['L1_p4'], 'reason': 'Slow convergence is the small-step symptom.'}
            return {'verdict': 'no_confusion', 'confused_with': '', 'evidence_chunk_ids': [],
                    'reason': 'Sample decision: no specific confusion.'}
        if purpose in ('verify_confusion', 'verify_and_probe'):   # the fused call also writes the probe question
            ok = 'too small' in user
            return {'covered': True, 'supported': ok, 'reason': 'sample', 'question': PROBE if ok else None}
        if purpose == 'llm_tutor':   # the one-call pure-LLM tutor, scripted: explain + a reinforcement question
            q = next((q for q in data['questions'] if q['prompt'] in user), None)
            others = [x for x in data['questions'] if q and x['topic'] == q['topic'] and x['prompt'] != q['prompt']]
            return {'action': 'explain', 'reason': 'Sample decision: explain, then practise.',
                    'explanation': q['explanation'] if q else 'Review the cited material.', 'explanation_supported': bool(q),
                    'explanation_chunk_ids': q['source_chunk_ids'] if q else [], 'weak_topics': [],
                    'question': others[0] if others else None}
        if purpose == 'agent_decision':
            # This walkthrough illustrates the interface, not model performance.
            return {'action': 'explain', 'topic': '', 'source_chunk_ids': [],
                    'reason': 'Sample decision: review the source explanation, then try a follow-up.'}
        raise ValueError(f'Unsupported sample response: {purpose}')

    llm = ScriptedLLM(respond)
    index = RetrievalIndex(chunks, use_embeddings=False)
    policy = (HybridAgentPolicy(llm) if strategy == 'Agent'
              else HistoryRulePolicy() if strategy == 'History rule' else RuleBasedPolicy())
    ctl = QuizController(index, data['topics'], llm, policy, n_initial=3)
    ctl.start()
    return dict(chunks=chunks, report=ParseReport(chunks=chunks), index=index, topics=data['topics'],
                controller=ctl, feedback=None, demo=True, workspace_view='practice')
