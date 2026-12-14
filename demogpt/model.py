import os
import textwrap
from time import sleep

import autopep8
from openai import OpenAI
import streamlit as st
from tqdm import trange

from demogpt.chains.chains import Chains
from demogpt.chains.task_chains import TaskChains
from demogpt.chains.task_chains_seperate import TaskChainsSeperate
from demogpt.utils import (getCodeSnippet, getCodeSnippetSeperate,
                           getFunctionNames, init, initSeperate,
                           reorderTasksForChatApp)


class DemoGPT:
    last_models_error = None

    def __init__(
        self,
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
        model_name="gpt-4o-mini",
        max_steps=10,
        plan_max_steps = 3,
        openai_api_base="",
    ):
        openai_api_key = (openai_api_key or "").strip()
        assert len(
            openai_api_key
        ), "Either give openai_api_key as an argument or put it in the environment variable"
        self.model_name = model_name
        self.openai_api_key = openai_api_key
        self.max_steps = max_steps  # max iteration for refining the model purpose
        self.plan_max_steps = plan_max_steps # max iteration for refining the plan
        self.openai_api_base = openai_api_base
        self.FAIL_MESSAGE = """🚀✨ Impressive! While DemoGPT can handle a galaxy of app ideas, 
        you've shot for the stars with a unique one. We're ramping up our engines to meet such visionary requests. 
        Give us a little time, and we'll be right there with you.\n\n📧
        Care to leave your email? We'll notify you when we're ready for this stellar journey!"""
        
        self.gpt4_message = """
🚫 Access Denied to {model_name}!

Hey there! It looks like you're trying to create an app with {model_name}, but unfortunately, you don't have the required access. Fear not! You can:

Upgrade your access through OpenAI's platform.
Opt for another model that you have access to and give it another whirl.
We appreciate your understanding and look forward to seeing what you create! 😊
            """
        self.available_models = self.get_available_models(openai_api_key, openai_api_base)
        self._initLlm()
    
    @classmethod
    def get_available_models(cls, openai_api_key, openai_api_base=""):
        """Return the GPT models available to the given API key.

        An empty list is returned instead of raising when the models endpoint
        cannot be reached so that the UI can surface a clearer message. The
        last error is kept on the class so callers can display it.
        """
        cls.last_models_error = None
        openai_api_key = (openai_api_key or "").strip()
        if not openai_api_key:
            return []
        try:
            client_kwargs = {"api_key": openai_api_key}
            if openai_api_base:
                client_kwargs["base_url"] = openai_api_base
            client = OpenAI(**client_kwargs)
            models = client.models.list()
            return [model.id for model in models.data if "gpt" in model.id]
        except Exception as e:
            cls.last_models_error = str(e)
            return []
        
        
    def _initLlm(self):
        """Initialize LLM chains without model validation."""
        Chains.setLlm(
            self.model_name, self.openai_api_key, openai_api_base=self.openai_api_base, has_gpt4=self.hasGPT4
        )
        TaskChains.setLlm(
            self.model_name, self.openai_api_key, openai_api_base=self.openai_api_base
        )
        TaskChainsSeperate.setLlm(
            self.model_name, self.openai_api_key, openai_api_base=self.openai_api_base
        )

    @property
    def hasGPT4(self):
        return any(m.startswith("gpt-4") for m in self.available_models)

    def setModel(self, model_name):
        self.model_name = model_name
        
        assert self.model_name, f"No model is selected, the selected model is {self.model_name}" 
        # Only enforce availability when the models endpoint could be reached.
        # If it failed (network, proxy, custom base URL), let the actual API
        # call report the real error instead of a misleading access message.
        if self.available_models:
            assert self.model_name in self.available_models , self.gpt4_message.format(model_name=self.model_name)
        self._initLlm()

    def __repr__(self) -> str:
        return f"DemoGPT(model_name='{self.model_name}',max_steps={self.max_steps})"

    def callForChat(
        self,
        instruction="Create a translation system that converts English to French",
        title="",
        app_type={}
    ):
        
        yield {
            "stage": "system_inputs",
            "completed": False,
            "percentage": 0,
            "done": False,
            "message": "System inputs are being detected...",
            "failed": False,
        }

        system_inputs = Chains.systemInputs(instruction=instruction)

        yield {
            "stage": "plan",
            "completed": False,
            "percentage": 10,
            "done": False,
            "message": "Plan creation has started...",
            "failed": False,
        }

        plan = Chains.planWithInputs(
            instruction=instruction, system_inputs=system_inputs, app_type=app_type
        )

        yield {
            "stage": "plan",
            "completed": True,
            "percentage": 20,
            "done": False,
            "message": "Plan has been generated.",
            "failed": False,
        }

        sleep(1)

        yield {
            "stage": "plan_controlling",
            "completed": True,
            "percentage": 25,
            "done": False,
            "message": "Plan is being controlled.",
            "failed": False,
        }

        plan_controller_result = Chains.planController(plan=plan, app_type=app_type)

        for _ in trange(self.plan_max_steps):
            if not plan_controller_result["valid"]:
                plan = Chains.planRefiner(
                    instruction=instruction,
                    plan=plan,
                    feedback=plan_controller_result["feedback"],
                    app_type=app_type,
                )
                plan_controller_result = Chains.planController(
                    plan=plan, app_type=app_type
                )
            else:
                break

        yield {
            "stage": "task",
            "completed": False,
            "percentage": 30,
            "done": False,
            "message": "Task generation has started...",
            "failed": False,
        }

        task_list = Chains.tasks(
            instruction=instruction, plan=plan, app_type=app_type
        )

        yield {
            "stage": "task",
            "completed": True,
            "percentage": 50,
            "done": False,
            "message": "Tasks have been generated.",
            "tasks": task_list,
            "failed": False,
        }

        sleep(1)

        yield {
            "stage": "task_controlling",
            "completed": True,
            "percentage": 55,
            "done": False,
            "message": "Tasks are being controlled.",
            "failed": False,
        }

        task_controller_result = Chains.taskController(
            tasks=task_list, app_type=app_type
        )

        for _ in trange(self.max_steps):
            if not task_controller_result["valid"]:
                try:
                    task_list = Chains.refineTasks(
                        instruction=instruction,
                        tasks=task_list,
                        feedback=task_controller_result["feedback"],
                        app_type=app_type,
                    )
                    task_controller_result = Chains.taskController(
                        tasks=task_list, app_type=app_type
                    )
                except Exception as e:
                    print(e)
                    if "16k" in Chains.model:
                        break
                    st.toast(
                        "To increase the window size, changing model type to gpt-4o-mini"
                    )
                    Chains.setModel("gpt-4o-mini")
            else:
                break

        if not task_controller_result["valid"]:

            yield {
                "stage": "task",
                "completed": False,
                "percentage": 100,
                "done": False,
                "message": self.FAIL_MESSAGE,
                "failed": True,
            }

        else:
            
            title = Chains.title(instruction=instruction)
            
            task_list = reorderTasksForChatApp(task_list) # for chat apps, remove the code between chat input and chat output

            code_snippets = init(title)

            sleep(1)

            yield {
                "stage": "draft",
                "completed": False,
                "percentage": 60,
                "done": False,
                "message": "Converting tasks to code snippets...",
                "title":title
            }

            num_of_tasks = len(task_list)

            for i, task in enumerate(task_list):
                code = getCodeSnippet(instruction, task, code_snippets, self.max_steps)
                code = "#" + task["description"] + "\n" + code
                code_snippets += code
                yield {
                    "stage": "draft",
                    "completed": i + 1 == num_of_tasks,
                    "percentage": 60 + int(20 * (i + 1) / num_of_tasks),
                    "done": False,
                    "message": f"{i+1}/{num_of_tasks} tasks have been converted to code",
                    "code": code,
                    "title":title
                }

            sleep(1)

            yield {
                "stage": "draft",
                "completed": False,
                "percentage": 85,
                "done": False,
                "message": "Code snippets are being combined...",
                "title":title
            }

            final_code = code_snippets
            # finalize the format
            final_code = autopep8.fix_code(final_code)
            
            final_code = Chains.addAboutAndHTU(instruction, title, final_code, plan)

            yield {
                "stage": "final",
                "completed": True,
                "percentage": 100,
                "done": True,
                "message": "Final code has been generated. Directing to the demo page...",
                "code": final_code,
                "title":title
            }
            
    def __call__(self, instruction, title=""):
        try:
            for data in self.run(instruction):
                yield data  
        except Exception as e:
            print(e)
            yield {
                "stage": "task",
                "completed": False,
                "percentage": 100,
                "done": False,
                "message": self.FAIL_MESSAGE,
                "failed": True
                }
    def run(
        self,
        instruction="Create a translation system that converts English to French",
        title="",
    ):
        
        def getCode(imports, functions, prefix, inputs, outputs, how_to, about, title):
            return f"""
{imports}

{functions}

{prefix}

{how_to}

{about}

with st.form(key="form"):
    st.title('{title}')
{inputs}
    submit_button = st.form_submit_button(label='Submit')
    if not openai_api_key:
        st.warning('Please enter your OpenAI API key!', icon='⚠')
    if submit_button:
{outputs}
"""
        yield {
            "stage": "system_inputs",
            "completed": False,
            "percentage": 0,
            "done": False,
            "message": "System inputs are being detected...",
            "failed": False,
        }

        app_type = Chains.appType(instruction=instruction)
        
        if app_type["is_chat"] == "true":
            for data in self.callForChat(instruction, app_type=app_type):
                yield data            
        else:
        
            system_inputs = Chains.systemInputs(instruction=instruction)

            yield {
                "stage": "plan",
                "completed": False,
                "percentage": 10,
                "done": False,
                "message": "Plan creation has started...",
                "failed": False,
            }
            
            sleep(10)

            plan = Chains.planWithInputs(
                instruction=instruction, system_inputs=system_inputs, app_type=app_type
            )

            yield {
                "stage": "plan",
                "completed": True,
                "percentage": 20,
                "done": False,
                "message": "Plan has been generated.",
                "failed": False,
            }

            sleep(1)

            yield {
                "stage": "plan_controlling",
                "completed": True,
                "percentage": 25,
                "done": False,
                "message": "Plan is being controlled.",
                "failed": False,
            }

            plan_controller_result = Chains.planController(plan=plan, app_type=app_type)

            for _ in trange(self.plan_max_steps):
                sleep(10)
                if not plan_controller_result["valid"]:
                    plan = Chains.planRefiner(
                        instruction=instruction,
                        plan=plan,
                        feedback=plan_controller_result["feedback"],
                        app_type=app_type,
                    )
                    plan_controller_result = Chains.planController(
                        plan=plan, app_type=app_type
                    )
                else:
                    break

            yield {
                "stage": "task",
                "completed": False,
                "percentage": 30,
                "done": False,
                "message": "Task generation has started...",
                "failed": False,
            }

            task_list = Chains.tasks(
                instruction=instruction, plan=plan, app_type=app_type
            )

            yield {
                "stage": "task",
                "completed": True,
                "percentage": 50,
                "done": False,
                "message": "Tasks have been generated.",
                "tasks": task_list,
                "failed": False,
            }

            sleep(1)

            yield {
                "stage": "task_controlling",
                "completed": True,
                "percentage": 55,
                "done": False,
                "message": "Tasks are being controlled.",
                "failed": False,
            }

            task_controller_result = Chains.taskController(
                tasks=task_list, app_type=app_type
            )

            for _ in trange(self.max_steps):
                sleep(10)
                if not task_controller_result["valid"]:
                    try:
                        task_list = Chains.refineTasks(
                            instruction=instruction,
                            tasks=task_list,
                            feedback=task_controller_result["feedback"],
                            app_type=app_type,
                        )
                        task_controller_result = Chains.taskController(
                            tasks=task_list, app_type=app_type
                        )
                    except Exception as e:
                        print(e)
                        if "16k" in Chains.model:
                            break
                        st.toast(
                            "To increase the window size, changing model type to gpt-4o-mini"
                        )
                        Chains.setModel("gpt-4o-mini")
                else:
                    break

            if not task_controller_result["valid"]:

                yield {
                    "stage": "task",
                    "completed": False,
                    "percentage": 100,
                    "done": False,
                    "message": self.FAIL_MESSAGE,
                    "failed": True,
                }

            else:
                
                imports = ""
                functions = ""
                inputs = ""
                outputs = ""
                
                title = Chains.title(instruction=instruction)
                
                task_list = reorderTasksForChatApp(task_list) # for chat apps, remove the code between chat input and chat output
                
                res = initSeperate(title)
                
                prefix = res["prefix"]
                
                imports = res["imports"]
                
                code_snippets = res["code"]
                
                sleep(1)

                yield {
                    "stage": "draft",
                    "completed": False,
                    "percentage": 60,
                    "done": False,
                    "message": "Converting tasks to code snippets...",
                    "title":title
                }

                num_of_tasks = len(task_list)

                for i, task in enumerate(task_list):
                    res = getCodeSnippetSeperate(instruction, task, code_snippets, self.max_steps)
                    code = "#" + task["description"] + "\n" + res["code"]
                    
                    if res["imports"] not in imports:
                        imports += res["imports"] + "\n"
                    functions += res["functions"] + "\n"
                    inputs += res["inputs"] + "\n"
                    outputs += res["outputs"] + "\n"
                    
                    code_snippets += code
                    
                    yield {
                        "stage": "draft",
                        "completed": i + 1 == num_of_tasks,
                        "percentage": 60 + int(20 * (i + 1) / num_of_tasks),
                        "done": False,
                        "message": f"{i+1}/{num_of_tasks} tasks have been converted to code",
                        "code": code,
                        "title":title
                    }

                sleep(1)

                yield {
                    "stage": "draft",
                    "completed": False,
                    "percentage": 85,
                    "done": False,
                    "message": "Code snippets are being combined...",
                    "title":title
                }
                
                inputs = textwrap.indent(inputs, 4*' ')
                outputs = textwrap.indent(outputs, 8*' ')
                
                how_to, about = Chains.getAboutAndHTU(instruction, title, plan)
                
                final_code = getCode(imports, functions, prefix, inputs, outputs, how_to, about, title)
                # finalize the format
                final_code = autopep8.fix_code(final_code)

                yield {
                    "stage": "final",
                    "completed": True,
                    "percentage": 100,
                    "done": True,
                    "message": "Final code has been generated. Directing to the demo page...",
                    "code": final_code,
                    "title":title
                }