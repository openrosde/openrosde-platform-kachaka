#!/usr/bin/env python3
# -*- coding: utf-8 -*-

###########################################################
#               WARNING: Generated code!                  #
#              **************************                 #
# Manual changes may get lost if file is generated again. #
# Only code inside the [MANUAL] tags will be kept.        #
###########################################################

"""
Define Kachaka Example Behavior.

Example of a FlexBE behavior for a Kachaka robot.
The robot moves to a location of its map, speaks, and returns to its charger.

Created on Wed Dec 30 2026
@author: Lotfi El Hafi
"""


from flexbe_core import Autonomy
from flexbe_core import Behavior
from flexbe_core import ConcurrencyContainer
from flexbe_core import Logger
from flexbe_core import OperatableStateMachine
from flexbe_core import PriorityContainer
from flexbe_core import initialize_flexbe_core
from openrosde_kachaka_flexbe_states.kachaka_command_state import KachakaCommandState

# Additional imports can be added inside the following tags
# [MANUAL_IMPORT]

# [/MANUAL_IMPORT]


class KachakaExampleBehaviorSM(Behavior):
    """
    Define Kachaka Example Behavior.

    Example of a FlexBE behavior for a Kachaka robot.
    The robot moves to a location of its map, speaks, and returns to its charger.
    """

    def __init__(self, node):
        super().__init__()
        self.name = 'Kachaka Example Behavior'

        # parameters of this behavior
        self.add_parameter('location', 'L01')
        self.add_parameter('text', 'こんにちは')

        # references to used behaviors
        initialize_flexbe_core(node)

        # Additional initialization code can be added inside the following tags
        # [MANUAL_INIT]

        # [/MANUAL_INIT]

        # Behavior comments:

    def create(self):
        # x:833 y:90, x:433 y:290
        _state_machine = OperatableStateMachine(outcomes=['finished', 'failed'])

        # Additional creation code can be added inside the following tags
        # [MANUAL_CREATE]

        # [/MANUAL_CREATE]
        with _state_machine:
            # x:125 y:74
            OperatableStateMachine.add('MoveToLocation',
                                       KachakaCommandState(command='move_to_location', target=self.location),
                                       transitions={'done': 'Speak', 'failed': 'failed'},
                                       autonomy={'done': Autonomy.Off, 'failed': Autonomy.Off})

            # x:375 y:74
            OperatableStateMachine.add('Speak',
                                       KachakaCommandState(command='speak', target=self.text),
                                       transitions={'done': 'ReturnHome', 'failed': 'failed'},
                                       autonomy={'done': Autonomy.Off, 'failed': Autonomy.Off})

            # x:575 y:74
            OperatableStateMachine.add('ReturnHome',
                                       KachakaCommandState(command='return_home'),
                                       transitions={'done': 'finished', 'failed': 'failed'},
                                       autonomy={'done': Autonomy.Off, 'failed': Autonomy.Off})

        return _state_machine

    # Private functions can be added inside the following tags
    # [MANUAL_FUNC]

    # [/MANUAL_FUNC]
