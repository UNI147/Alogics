import json
import random
import time
import re
import sys
import textwrap
import threading
from collections import deque

# ------------------------------------------------------------
# Компонент "Правило"
# ------------------------------------------------------------
class Rule:
    def __init__(self, rid: int, condition_src: str, action_src: str,
                 target_type='object', created_at=0):
        self.id = rid
        self.condition_src = condition_src.strip()
        self.action_src = action_src.strip()
        self.target_type = target_type
        self.created_at = created_at
        self.activations = 0
        self.last_triggered = -1
        self.condition_func = self._compile_condition()
        self.action_func = self._compile_action()

    def _compile_condition(self):
        code = textwrap.dedent(f"""
        def condition(world, obj):
            return ({self.condition_src})
        """)
        return self._exec_func(code, 'condition')

    def _compile_action(self):
        code = textwrap.dedent(f"""
        def action(world, obj):
            {self.action_src}
        """)
        return self._exec_func(code, 'action')

    def _exec_func(self, code, name):
        namespace = {'world': None, 'obj': None}
        try:
            exec(code, namespace)
        except Exception as e:
            if name == 'condition':
                return lambda world, obj: False
            else:
                return lambda world, obj: None
        return namespace[name]

    def to_dict(self):
        return {
            'id': self.id,
            'condition_src': self.condition_src,
            'action_src': self.action_src,
            'target_type': self.target_type,
            'created_at': self.created_at,
            'activations': self.activations
        }

    @classmethod
    def from_dict(cls, data):
        rule = cls(data['id'], data['condition_src'], data['action_src'],
                   data['target_type'], data['created_at'])
        rule.activations = data['activations']
        return rule

# ------------------------------------------------------------
# Мир
# ------------------------------------------------------------
class World:
    def __init__(self):
        self.tick = 0
        self.paused = True
        self.speed_factor = 1.0
        self.objects: dict[int, dict] = {}
        self.rules: list[Rule] = []
        self.next_object_id = 1
        self.next_rule_id = 1
        self.meta_interval = random.randint(5, 20)
        self.meta_timer = self.meta_interval
        self.max_rules = 20
        self.max_objects = 1000
        self._changes_this_tick = 0
        self._ticks_without_change = 0
        self._collapse_threshold = 50
        self._recent_creations = deque(maxlen=10)
        self._recent_deletions = deque(maxlen=10)

    def create_object(self, type: str, **properties):
        if len(self.objects) >= self.max_objects:
            old = random.choice(list(self.objects.keys()))
            del self.objects[old]
        obj = {'id': self.next_object_id, 'type': type}
        obj.update(properties)
        self.objects[self.next_object_id] = obj
        self.next_object_id += 1
        self._register_change()
        self._recent_creations.append(type)
        return obj['id']

    def delete_object(self, obj_id):
        if obj_id in self.objects:
            del self.objects[obj_id]
            self._register_change()
            self._recent_deletions.append('?')

    def get_objects_of_type(self, obj_type):
        return [o for o in self.objects.values() if o.get('type') == obj_type]

    def set_property(self, obj, key, value):
        obj[key] = value
        self._register_change()

    def get_all_objects(self):
        return list(self.objects.values())

    def _register_change(self):
        self._changes_this_tick += 1

    def step(self):
        if self.paused:
            return
        self.tick += 1
        self._changes_this_tick = 0
        rules_snapshot = self.rules[:]
        for rule in rules_snapshot:
            try:
                if rule.target_type == 'world':
                    if rule.condition_func(self, None):
                        rule.action_func(self, None)
                        rule.activations += 1
                        rule.last_triggered = self.tick
                else:
                    for obj_id, obj in list(self.objects.items()):
                        if rule.condition_func(self, obj):
                            rule.action_func(self, obj)
                            rule.activations += 1
                            rule.last_triggered = self.tick
            except Exception:
                pass
        if self._changes_this_tick == 0:
            self._ticks_without_change += 1
        else:
            self._ticks_without_change = 0
        self.meta_timer -= 1
        if self.meta_timer <= 0:
            self._meta_step()
            self.meta_interval = random.randint(5, 20)
            self.meta_timer = self.meta_interval
        if self._ticks_without_change >= self._collapse_threshold:
            self._revive_world()
            self._ticks_without_change = 0

    def _meta_step(self):
        choice = random.random()
        if len(self.rules) < 5:
            add_prob, mod_prob, del_prob = 0.6, 0.3, 0.1
        elif len(self.rules) >= self.max_rules:
            add_prob, mod_prob, del_prob = 0.0, 0.4, 0.6
        else:
            add_prob, mod_prob, del_prob = 0.3, 0.4, 0.3
        r = random.random()
        if r < add_prob and len(self.rules) < self.max_rules:
            self._add_rule()
        elif r < add_prob + mod_prob:
            self._modify_rule()
        else:
            self._delete_rule()
        self._resolve_contradictions()

    def _add_rule(self):
        if len(self.rules) >= self.max_rules:
            self._delete_least_active_rule()
        cond_templates = [
            "obj['type'] == '{type}'",
            "obj.get('temperature', 0) > {temp}",
            "obj.get('energy', 0) < {energy}",
            "len(world.get_objects_of_type('{type}')) > {count}",
            "world.tick % {period} == 0",
            "random.random() < 0.3",
        ]
        action_templates = [
            "world.create_object(type='{type}', color='{color}')",
            "world.delete_object(obj['id'])",
            "obj['energy'] = obj.get('energy', 0) + {inc}",
            "obj['temperature'] = obj.get('temperature', 20) + {delta}",
            "world.set_property(obj, 'state', '{state}')",
        ]
        existing_types = {o['type'] for o in self.objects.values()}
        if not existing_types:
            existing_types = {'particle', 'node'}
        target_type = random.choice(list(existing_types))
        cond = random.choice(cond_templates).format(
            type=target_type,
            temp=random.randint(100, 500),
            energy=random.randint(10, 50),
            count=random.randint(1, 5),
            period=random.choice([5, 10, 15]),
        )
        action = random.choice(action_templates).format(
            type=random.choice(list(existing_types.union({'spark', 'void', 'crystal'}))),
            color=random.choice(['red', 'blue', 'green', 'white']),
            inc=random.randint(5, 20),
            delta=random.randint(-30, 30),
            state=random.choice(['active', 'inert', 'decaying']),
        )
        target_type_rule = 'world' if random.random() < 0.1 else 'object'
        rule = Rule(self.next_rule_id, cond, action, target_type_rule, self.tick)
        self.rules.append(rule)
        self.next_rule_id += 1

    def _modify_rule(self):
        if not self.rules:
            return
        rule = random.choice(self.rules)
        if random.random() < 0.5 and 'and' not in rule.condition_src:
            extra = random.choice([
                "obj.get('energy', 0) > 10",
                "world.tick % 3 == 0",
                "random.random() > 0.2",
            ])
            rule.condition_src = f"({rule.condition_src}) and ({extra})"
        else:
            if 'world.create_object' in rule.action_src:
                new_type = random.choice(['spark', 'node', 'void', 'echo'])
                rule.action_src = re.sub(r"type='\w+'", f"type='{new_type}'", rule.action_src)
            elif '+=' in rule.action_src or '-=' in rule.action_src:
                rule.action_src = re.sub(r'\d+', str(random.randint(5, 30)), rule.action_src, count=1)
        rule.condition_func = rule._compile_condition()
        rule.action_func = rule._compile_action()

    def _delete_rule(self):
        if not self.rules:
            return
        self.rules.sort(key=lambda r: r.activations)
        self.rules.pop(0)

    def _delete_least_active_rule(self):
        if not self.rules:
            return
        min_activations = min(r.activations for r in self.rules)
        candidates = [r for r in self.rules if r.activations == min_activations]
        self.rules.remove(random.choice(candidates))

    def _resolve_contradictions(self):
        to_remove = set()
        for i, r1 in enumerate(self.rules):
            for r2 in self.rules[i+1:]:
                if self._are_contradictory(r1, r2):
                    victim = r1 if r1.created_at > r2.created_at else r2
                    to_remove.add(victim.id)
        if to_remove:
            self.rules = [r for r in self.rules if r.id not in to_remove]

    def _are_contradictory(self, r1, r2):
        create_match = re.search(r"world\.create_object\(type='(\w+)'", r1.action_src)
        if not create_match:
            return False
        created_type = create_match.group(1)
        if 'world.delete_object' not in r2.action_src:
            return False
        if created_type in r2.condition_src:
            return True
        return False

    def _revive_world(self):
        for _ in range(random.randint(3, 7)):
            self.create_object(type=random.choice(['particle', 'node', 'spark']),
                               energy=random.randint(50, 100),
                               temperature=random.randint(20, 200))
        revive_rule = Rule(
            self.next_rule_id,
            condition_src="True",
            action_src=f"world.create_object(type='particle', energy=50)",
            target_type='world',
            created_at=self.tick
        )
        self.rules.append(revive_rule)
        self.next_rule_id += 1
        print("[REVIVE] Мир оживлён новыми объектами и генератором.")

    def set_speed(self, factor):
        self.speed_factor = max(0.1, factor)

    def start(self):
        self.paused = False

    def pause(self):
        self.paused = True

    def to_dict(self):
        return {
            'tick': self.tick,
            'paused': self.paused,
            'speed_factor': self.speed_factor,
            'next_object_id': self.next_object_id,
            'next_rule_id': self.next_rule_id,
            'meta_interval': self.meta_interval,
            'meta_timer': self.meta_timer,
            'max_rules': self.max_rules,
            'max_objects': self.max_objects,
            'ticks_without_change': self._ticks_without_change,
            'objects': list(self.objects.values()),
            'rules': [r.to_dict() for r in self.rules],
        }

    @classmethod
    def from_dict(cls, data):
        world = cls()
        world.tick = data['tick']
        world.paused = data['paused']
        world.speed_factor = data['speed_factor']
        world.next_object_id = data['next_object_id']
        world.next_rule_id = data['next_rule_id']
        world.meta_interval = data['meta_interval']
        world.meta_timer = data['meta_timer']
        world.max_rules = data.get('max_rules', 20)
        world.max_objects = data.get('max_objects', 1000)
        world._ticks_without_change = data.get('ticks_without_change', 0)
        for obj in data['objects']:
            world.objects[obj['id']] = obj
        for rdata in data['rules']:
            world.rules.append(Rule.from_dict(rdata))
        return world

    def save(self, filename):
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(self.to_dict(), f, indent=2, ensure_ascii=False)
        print(f"Симуляция сохранена в {filename}")

    @classmethod
    def load(cls, filename):
        with open(filename, 'r', encoding='utf-8') as f:
            data = json.load(f)
        world = cls.from_dict(data)
        print(f"Симуляция загружена из {filename}")
        return world

# ------------------------------------------------------------
# Интерактивная консоль
# ------------------------------------------------------------
def simulation_worker(sim_state, stop_event):
    """Фоновый поток: крутит world.step() с учётом скорости."""
    while not stop_event.is_set():
        with sim_state['lock']:
            world = sim_state['world']
            if not world.paused:
                world.step()
        delay = 0.5 / sim_state['world'].speed_factor
        stop_event.wait(delay)

def main():
    print("=== Хаотический симулятор правил ===")
    print("Команды: start, pause, step, speed N, save FILE, load FILE, status, quit")

    sim_state = {
        'world': World(),
        'lock': threading.Lock()
    }
    stop_event = threading.Event()

    sim_thread = threading.Thread(target=simulation_worker, args=(sim_state, stop_event), daemon=True)
    sim_thread.start()

    try:
        while True:
            cmd = input("> ").strip().lower()
            if cmd == 'quit':
                break
            elif cmd == 'start':
                with sim_state['lock']:
                    sim_state['world'].start()
                print("Пауза снята. Правила начнут изменяться.")
            elif cmd == 'pause':
                with sim_state['lock']:
                    sim_state['world'].pause()
                print("Пауза.")
            elif cmd == 'step':
                with sim_state['lock']:
                    world = sim_state['world']
                    was_paused = world.paused
                    if world.paused:
                        world.paused = False
                    world.step()
                    if was_paused:
                        world.paused = True
                print(f"Тик: {world.tick}")
            elif cmd.startswith('speed'):
                parts = cmd.split()
                if len(parts) == 2:
                    try:
                        factor = float(parts[1])
                        with sim_state['lock']:
                            sim_state['world'].set_speed(factor)
                        print(f"Скорость установлена на {factor}x")
                    except ValueError:
                        print("Некорректный множитель")
            elif cmd.startswith('save'):
                parts = cmd.split(maxsplit=1)
                if len(parts) == 2:
                    with sim_state['lock']:
                        sim_state['world'].save(parts[1])
                else:
                    print("save <имя_файла>")
            elif cmd.startswith('load'):
                parts = cmd.split(maxsplit=1)
                if len(parts) == 2:
                    try:
                        with sim_state['lock']:
                            sim_state['world'] = World.load(parts[1])
                    except FileNotFoundError:
                        print("Файл не найден")
                    except json.JSONDecodeError:
                        print("Ошибка чтения файла")
                else:
                    print("load <имя_файла>")
            elif cmd == 'status':
                with sim_state['lock']:
                    w = sim_state['world']
                    print(f"Тик: {w.tick} | Пауза: {'да' if w.paused else 'нет'}")
                    print(f"Объектов: {len(w.objects)} | Правил: {len(w.rules)}")
                    print(f"Шагов без изменений: {w._ticks_without_change}")
            else:
                print("Неизвестная команда")

    except KeyboardInterrupt:
        print("\nВыход.")
    finally:
        stop_event.set()
        sim_thread.join(timeout=1)

if __name__ == '__main__':
    main()
