"""Explicitly labelled offline walkthrough, using the repository's sample course."""
import json
from pathlib import Path

from coursepilot.llm import ScriptedLLM
from coursepilot.models import MaterialChunk
from coursepilot.parsing import ParseReport
from coursepilot.policy import AgentPolicy, RuleBasedPolicy
from coursepilot.retrieval import RetrievalIndex
from coursepilot.workflow import QuizController


def create_demo(strategy="Agent"):
    data = json.loads((Path(__file__).resolve().parent.parent / 'eval' / 'fixture_course.json').read_text())
    chunks = [MaterialChunk.from_dict(c) for c in data['chunks']]

    def respond(purpose, system, user):
        topic = user.splitlines()[0].removeprefix('Topic: ')
        if purpose.startswith('question:'):
            avoided = user.split('Do not repeat these existing questions:\n', 1)[-1].split('<lecture_material>', 1)[0]
            candidates = [q for q in data['questions'] if q['topic'] == topic and q['prompt'] not in avoided]
            return {'questions': candidates[:1]}
        if purpose == 'explain':
            q = next((q for q in data['questions'] if q['prompt'] in user), None)
            return {'explanation': q['explanation'] if q else 'Review the cited course material.',
                    'source_chunk_ids': q['source_chunk_ids'] if q else [], 'supported': bool(q)}
        if purpose == 'agent_decision':
            # This walkthrough illustrates the interface, not model performance.
            return {'action': 'explain', 'topic': '', 'source_chunk_ids': [],
                    'reason': 'Sample decision: review the source explanation, then try a follow-up.'}
        raise ValueError(f'Unsupported sample response: {purpose}')

    llm = ScriptedLLM(respond)
    index = RetrievalIndex(chunks, use_embeddings=False)
    policy = AgentPolicy(llm) if strategy == 'Agent' else RuleBasedPolicy()
    ctl = QuizController(index, data['topics'], llm, policy, n_initial=3)
    ctl.start()
    return dict(chunks=chunks, report=ParseReport(chunks=chunks), index=index, topics=data['topics'],
                controller=ctl, feedback=None, demo=True, workspace_view='practice')
