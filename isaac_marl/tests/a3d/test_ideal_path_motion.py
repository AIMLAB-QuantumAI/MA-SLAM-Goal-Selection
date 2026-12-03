from __future__ import annotations

import unittest

import numpy as np

from isaac_marl.integrations.isaac3d_goal.errors import Isaac3DNavigationError
from isaac_marl.integrations.isaac3d_goal.goal_follower import NavigationStatus
from isaac_marl.integrations.isaac3d_goal.ideal_path_motion import (
    plan_ideal_path_motion,
    sample_ideal_path_pose,
)
from isaac_marl.integrations.isaac3d_goal.occupancy_projection import FREE, GroundPlaneOccupancy


def _occupancy() -> GroundPlaneOccupancy:
    occupancy = GroundPlaneOccupancy(
        shape=(5, 7), cell=1.0, origin_xy=(0.0, 0.0),
        reachable_mask=np.ones((5, 7), dtype=np.bool_),
    )
    occupancy.belief.fill(FREE)
    return occupancy


class IdealPathMotionTests(unittest.TestCase):
    def test_simultaneous_motion_charges_longest_path_time(self):
        occupancy = _occupancy()
        plan = plan_ideal_path_motion(
            occupancy,
            start_xy=np.asarray([[0.5, 0.5], [0.5, 1.5], [0.5, 2.5], [0.5, 3.5]]),
            start_yaw_rad=np.zeros(4),
            goals_xy=[(2.5, 0.5), (1.5, 1.5), None, None],
            paths=[((0, 0), (0, 1), (0, 2)), ((1, 0), (1, 1)), None, None],
            speed_mps=1.0,
            time_budget_s=96.0,
        )
        self.assertEqual(plan.option_duration_s, 2.0)
        np.testing.assert_allclose(plan.path_length_m, [2.0, 1.0, 0.0, 0.0])
        np.testing.assert_allclose(plan.travelled_distance_m, [2.0, 1.0, 0.0, 0.0])
        np.testing.assert_allclose(plan.target_xy[:2], [[2.5, 0.5], [1.5, 1.5]])
        self.assertEqual(
            plan.status,
            (NavigationStatus.ARRIVED, NavigationStatus.ARRIVED,
             NavigationStatus.IDLE, NavigationStatus.IDLE),
        )

    def test_horizon_budget_clips_distance_at_n_metres_per_second(self):
        occupancy = _occupancy()
        plan = plan_ideal_path_motion(
            occupancy,
            start_xy=np.asarray([[0.5, 0.5], [0.5, 1.5], [0.5, 2.5], [0.5, 3.5]]),
            start_yaw_rad=np.zeros(4),
            goals_xy=[(3.5, 0.5), None, None, None],
            paths=[((0, 0), (0, 1), (0, 2), (0, 3)), None, None, None],
            speed_mps=1.5,
            time_budget_s=1.0,
        )
        self.assertEqual(plan.option_duration_s, 1.0)
        self.assertAlmostEqual(plan.travelled_distance_m[0], 1.5)
        np.testing.assert_allclose(plan.target_xy[0], [2.0, 0.5])
        self.assertEqual(plan.status[0], NavigationStatus.TIMED_OUT)

    def test_presentation_samples_are_smooth_and_end_exactly_at_source_target(self):
        occupancy = _occupancy()
        plan = plan_ideal_path_motion(
            occupancy,
            start_xy=np.asarray([[0.5, 0.5], [0.5, 1.5], [0.5, 2.5], [0.5, 3.5]]),
            start_yaw_rad=np.zeros(4),
            goals_xy=[(3.5, 0.5), (1.5, 1.5), None, None],
            paths=[
                ((0, 0), (0, 1), (0, 2), (0, 3)),
                ((1, 0), (1, 1)),
                None,
                None,
            ],
            speed_mps=1.0,
            time_budget_s=96.0,
        )
        samples = [
            sample_ideal_path_pose(plan, elapsed_s=min(index * 4.0 / 30.0, 3.0))
            for index in range(24)
        ]
        maximum_step = max(
            float(
                np.linalg.norm(
                    after.target_xy - before.target_xy,
                    axis=1,
                ).max()
            )
            for before, after in zip(samples, samples[1:])
        )
        self.assertLessEqual(maximum_step, 4.0 / 30.0 + 1e-12)
        np.testing.assert_allclose(samples[-1].target_xy, plan.target_xy)
        np.testing.assert_allclose(samples[-1].target_yaw_rad, plan.target_yaw_rad)
        np.testing.assert_allclose(samples[-1].travelled_distance_m, plan.travelled_distance_m)

    def test_unknown_or_noncontiguous_path_is_rejected(self):
        occupancy = _occupancy()
        occupancy.belief[0, 1] = -1
        kwargs = dict(
            start_xy=np.asarray([[0.5, 0.5], [0.5, 1.5], [0.5, 2.5], [0.5, 3.5]]),
            start_yaw_rad=np.zeros(4), goals_xy=[(2.5, 0.5), None, None, None],
            speed_mps=1.0, time_budget_s=96.0,
        )
        with self.assertRaisesRegex(Isaac3DNavigationError, "non-reachable-FREE"):
            plan_ideal_path_motion(
                occupancy, paths=[((0, 0), (0, 1), (0, 2)), None, None, None], **kwargs
            )
        occupancy.belief[0, 1] = FREE
        with self.assertRaisesRegex(Isaac3DNavigationError, "four-neighbour"):
            plan_ideal_path_motion(
                occupancy, paths=[((0, 0), (0, 2)), None, None, None], **kwargs
            )

    def test_idle_only_option_consumes_no_time(self):
        occupancy = _occupancy()
        plan = plan_ideal_path_motion(
            occupancy,
            start_xy=np.asarray([[0.5, 0.5], [0.5, 1.5], [0.5, 2.5], [0.5, 3.5]]),
            start_yaw_rad=np.zeros(4), goals_xy=[None] * 4, paths=[None] * 4,
            speed_mps=1.0, time_budget_s=96.0,
        )
        self.assertEqual(plan.option_duration_s, 0.0)
        self.assertEqual(plan.status, (NavigationStatus.IDLE,) * 4)


if __name__ == "__main__":
    unittest.main()
