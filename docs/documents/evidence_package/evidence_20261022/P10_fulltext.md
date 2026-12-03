## PDF page 1

272
IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023
Deep Reinforcement Learning for Decentralized
Multi-Robot Exploration With Macro Actions
Aaron Hao Tan
, Student Member, IEEE, Federico Pizarro Bejarano
, Student Member, IEEE, Yuhan Zhu,
Richard Ren, and Goldie Nejat
, Member, IEEE
Abstract—Cooperative multi-robot teams need to be able to ex-
plore cluttered and unstructured environments while dealing with
communication dropouts that prevent them from exchanging local
information to maintain team coordination. Therefore, robots need
to consider high-level teammate intentions during action selection.
In this letter, we present the ﬁrst Macro Action Decentralized Ex-
ploration Network (MADE-Net) using multi-agent deep reinforce-
ment learning (DRL) to address the challenges of communication
dropouts during multi-robot exploration in unseen, unstructured,
and cluttered environments. Simulated robot team exploration ex-
perimentswereconductedandcomparedagainstclassicalandDRL
methods where MADE-Net outperformed all benchmark methods
in terms of computation time, total travel distance, number of local
interactions between robots, and exploration rate across various
degrees of communication dropouts. A scalability study in 3D
environments showed a decrease in exploration time with MADE-
Net with increasing team and environment sizes. The experiments
presented highlight the effectiveness and robustness of our method.
Index Terms—Autonomous Agents, deep learning for robotics
and automation, search and rescue robots.
I. INTRODUCTION
M
ULTI-ROBOT exploration addresses the problem of a
robot team exploring an unknown environment to obtain
perception knowledge for spatial reasoning and awareness [1].
This is critical for cooperative robot applications ranging from
warehouse automation [2], to search and rescue (SAR) [3]. To
date, multi-robot coordination methods can be categorized as
centralized or decentralized. Centralized systems can achieve
optimal performance in terms of overall mission time and travel
distance; however, they suffer from single-point failures, poor
scalability, and their reliance on communication to exchange
sensory information for decision-making [4]. Therefore, these
systems are not well-suited in environments with unreliable
communication.Alternatively,decentralizedsystemscoordinate
through local communication with neighboring robots [5]. How-
ever, traditional architectures require strong domain knowledge
Manuscript received 8 September 2022; accepted 3 November 2022. Date of
publication 24 November 2022; date of current version 8 December 2022. This
letter was recommended for publication by Associate Editor X. Yu and Editor M.
A. Hsieh upon evaluation of the reviewers’ comments. This work was supported
in part by the Natural Sciences and Engineering Research Council of Canada
(NSERC), an NSERC Collaborative Research and Development (CRD) grant,
and in part by the Canada Research Chairs program (CRC). (Corresponding
author: Aaron Hao Tan.)
The authors are with the Autonomous Systems and Biomechatronics Lab-
oratory (ASBLab), Department of Mechanical and Industrial Engineering,
University of Toronto, Toronto, ON M5S 3G8, Canada (e-mail: aaronhao.
tan@utoronto.ca; federico.pizarrobejarano@mail.utoronto.ca; yuhanelle.zhu@
mail.utoronto.ca; richa.ren@mail.utoronto.ca; nejat@mie.utoronto.ca).
Digital Object Identiﬁer 10.1109/LRA.2022.3224667
for handcrafted heuristics to achieve the desired cooperation
behaviors [2]; thus, are limited to simple and speciﬁc tasks and
environments [6]. Additionally, robot coordination is dependent
on locally exchanged information, which results in overall de-
graded team performance during communication dropouts, as
robots only account for local goal attributes (i.e., distance and
time to travel) without consideration of teammates’ intentions
[7].
Recently, deep reinforcement learning (DRL) methods have
been used to solve challenging domains by learning directly
from the experiences collected by the robots within the task
environment [8]. These methods include our previous DRL
work for both robot navigation [9], [10], and exploration [11] in
unknown cluttered environments. However, only a handful have
incorporated DRL to solve multi-robot exploration problems
[5], [6], [12], [13], [14]. These methods have mainly employed
centralized systems that depend on constant information sharing
between the robots.
Macro actions are temporally extended actions consisting of
a series of primitive actions that last a single timestep [15].
As a result, macro actions describe high-level robot intentions
(i.e., expected goals to visit) instead of low-level robot actions
(i.e., directional movements), which enable asynchronous de-
cision making that directly reasons about goal selection and
teammates’ expected goals. This is advantageous for avoid-
ing redundant coverage during multi-robot exploration with
communication dropouts. However, to-date, DRL-based macro
action planners have only been applied for material handling and
warehouse delivery [16], [17] problems in known environments
with a priori knowledge of task sequences and locations; and
have not yet been applied to multi-robot exploration in unseen
environments.
In this paper, we introduce the ﬁrst DRL-based decentralized
multi-robot exploration approach that implicitly accounts for
teammate intentions during communication dropouts in un-
known environments. Namely, our unique contributions are:
1) the development of a new macro action based decentral-
ized exploration planner, called MADE-Net, that introduces
the utilization of a map feature extractor (MFE) network in
order to uniquely consider the spatial context of high-level
robot tasks within their environments. This enables MADE-
Net to generalize to unseen environments where task loca-
tions and completion sequences are unknown and can vary;
and 2) the introduction of a communication dropout tech-
nique using a communciation success probability (CSP) to
determine whether local teammate intentions are exchanged,
in order to learn communication invariant features for im-
plicit consideration of teammate intentions during decentralized
execution.
2377-3766 © 2022 IEEE. Personal use is permitted, but republication/redistribution requires IEEE permission.
See https://www.ieee.org/publications/rights/index.html for more information.
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 2

TAN et al.: DEEP REINFORCEMENT LEARNING FOR DECENTRALIZED MULTI-ROBOT EXPLORATION WITH MACRO ACTIONS
273
II. RELATED WORKS
Existing multi-robot exploration methods can be categorized
as: 1) classical [7], [18], [19], [20], [21], [22], [23], [24], [25],
[26], [27], [28], [29] or 2) deep reinforcement learning [5], [6],
[12], [13], [14].
A. Classical Methods for Multi-Robot Exploration
Classical decentralized methods use handcrafted heuristics
for robot goal allocation [1]. They can be either utility-based
[18], [22], [23], [25], [26], [27], [30], market-based [19], [20],
[21], [24], [28], [29], or planning-based [7].
Utility-based and market-based methods utilize a utility func-
tion to maximize the robot information gain [22], [23], or an
auction system to select goal bids based on estimated proﬁt
[28], [29], respectively. In both methods, the value of a goal
is estimated by the expected information gain [1], [25], or place
semantics [18], [26], while the costs include the travel distance
[25], [27], [30], time to goal [19], [20], [21], [24], and the
distance to teammates [25], [27].
In [7], a planning-based method was proposed using De-
centralized Markov Decision Process (Dec-MDP) and solved
via value iteration online. During communication dropouts, the
probability of a robot teammate in a particular state, given its last
known state and the timesteps elapsed since the last observation,
was incorporated into the state value estimation.
B. DRL Methods for Multi-Robot Exploration
Using DRL, robots can learn complex exploration strate-
gies through repeated interactions with their environments [31].
Existing approaches utilize either centralized [5], [6], [12], or
decentralized [13], [14] approaches during execution.
In [5], a CommNet-Explore model was used to learn multi-
robot cooperation behaviors in a dynamic 2D grid world. The
model consists of a communication channel where robots shared
their observations of local cells and trajectories for coordina-
tion. This was extended in [6] with an attention mechanism to
enable communication with only speciﬁc teammates based on
the relevancy of the messages. In [12], global map images that
contained robot positions, obstacles, and explored/unexplored
regions, were used as inputs to a Proximal Policy Optimization
(PPO) model to generate joint primitive directional actions for
the robot team.
In [13], [14], robots used centralized training for decentral-
ized execution (CTDE) to learn primitive exploration policies
that only required locally exchanged metric and topological
maps in structured open space environments. These methods
usedmulti-agentdeepdeterministicpolicygradient(MADDPG)
[13], and multi-agent PPO [14], for coordination in unknown
environments.
C. Summary of Limitations
In summary, classical methods utilize handcrafted heuristics
that require extensive manual tuning of utility and cost functions
to achieve the desired cooperative behaviors [11]. DRL methods
remove the need for handcrafted heuristics and learn cooperation
strategies directly from robot experience [6]; however, they
are either: 1) centralized and require constant communication
for coordination [5], [6], [12], or 2) planning occurs at the
primitive-level without consideration for high-level teammate
intentions which can result in redundant area coverage during
communication dropout [13], [14]. Namely, primitive-based
methods focus on short-term coverage rewards (i.e., area ex-
plored per primitive action), which do not directly transfer to
robots selecting complementary goals to visit (i.e., area explored
per macro action).
To the authors’ knowledge, DRL-based macro action planners
have only been proposed for multi-robot material handling and
warehouse delivery tasks [16], [17], where robots have full
communication with each other, and communication dropouts
are not considered during execution. Furthermore, these envi-
ronments are a priori known with pre-deﬁned task locations,
therefore, a ﬁxed static task completion sequence is executed.
To address these limitations, we introduce MADE-Net, the ﬁrst
macro action based multi-robot DRL approach for decentral-
ized exploration that uniquely accounts for high-level teammate
intentions during communication dropouts. We are the ﬁrst
to introduce a macro action planner that can: 1) generalize
to various unseen, unstructured and cluttered environments by
utilizing a MFE network to learn spatial invariant features, and 2)
implicitly account for teammate intentions during decentralized
exploration by utilizing a communication dropout technique
during centralized training to learn communication invariant
features.
III. THE MULTI-ROBOT EXPLORATION METHODOLOGY
In this section, we deﬁne the multi-robot exploration problem
and present our novel MADE-Net architecture.
A. Problem Deﬁnition
Thedecentralizedmulti-robotexplorationproblemconsistsof
a team of mobile robots, I = {I1, ..In}, cooperatively exploring
anunknownenvironmentwhilegeneratingaglobalmap,ℳ.The
environment is represented by a grid map, whose conﬁguration
is cluttered and unstructured (e.g., containing irregular-shaped
obstacles). Each robot is equipped with perception sensors with
a ﬁxed sensing range, ds. During deployment, robots can ex-
change their local map mi, local position, xi ∈X, and explo-
ration goal positions, gi ∈X, if within: 1) communication range
(deﬁned by the sensing range, ds), and 2) line of sight (LoS), not
obstructed by obstacles from each other. The objective is to max-
imize the combined area explored, |E|, over the joint distance
traveled, D, for each discrete timestep, t, during exploration:
max
⎡
⎣
h

j=1
D−1
j
|E|j
⎤
⎦,
(1)
where h denotes the total number of timesteps in an episode.
B. MacDec-POMDP Model for Multi-Robot Exploration
We model the decentralized multi-robot exploration prob-
lem as a Macro Action Decentralized Partially Observ-
able
Markov
Decision
Process
(MacDec-POMDP)
[32].
A MacDec-POMDP is deﬁned by the tuple ⟨I, S, {Mi},
{Ai}, T, R, {Zi}, {ΩI}, ζi, O, h⟩. Herein, S denotes the set of
environment states. Each exploration action is represented as a
macro action which requires a sequence of primitive actions,
ai ∈Ai, over a duration of timesteps to complete. The set of
available macro actions for robot i is denoted as, Mi ∈M.
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 3

274
IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023
Fig. 1.
MADE-Net architecture with centralized training and decentralized execution. The grid world environment (right) includes obstacles (black), free space
(white) and robots (blue, orange, green). Convolution, concatenation and fully connected layers are denoted by C, CONCAT, F, respectively.
A reward is determined by the reward function, R, based on
ai, taken in s at t. Macro observations, zi ∈ζi, are high-level
representations of the environment (i.e., robot and teammate
positions, maps), while primitive observations, oi ∈Ωi, are
sensory depth data used to extract cell occupancy for obstacle
and teammate detection. oi and zi are generated by probability
functions Oi(oi, ai, s), and Zi(zi, mi, s), respectively. Robots
receive zi at each timestep where macro actions are terminated⃗τ,
whileoi isreceivedateacht.Thetransitionfunctionisdeﬁnedby
T(s′,⃗τ, s,⃗m) = Pr (s′,⃗τ | s,⃗m), where⃗m is the joint macro
action. The goal is to ﬁnd a set of decentralized policies, ΨI,
where the value of the combined joint policy, Ψ = {Ψi}i∈I,
is optimized to achieve maximum expected team rewards over
the horizon, h, of an episode. so is the initial state, and γ is a
discount factor for future rewards, r [17]:
Ψ∗= arg max
Ψ E
h−1

t=0
γt r (s (t) ,⃗a (t)) |s0, Ψ

.
(2)
C. Multi-Robot Exploration Architecture
The novel DRL macro action based multi-robot exploration
architecture proposed in this work is presented in Fig. 1, which
consists of both the Centralized Training and Decentralized
Execution sub-systems. The objective is to learn robot team be-
haviors and intentions with the Centralized Training sub-system
while executing team exploration with local perception using
the Decentralized Execution sub-system. The Policy Optimiza-
tion module updates both the Centralized and Decentralized
Exploration Policy during training where macro actions are
executed simultaneously via the Navigation Controller module
using parallel environments. The following sections discuss the
main modules of the architecture in detail.
1) Macro Observations: The proposed Macro Observation
module features four submodules; namely, Localization, Team-
mate Detection, Mapping and Goal Extraction, to process
the oi obtained from the robot Sensors into zi. Speciﬁcally,
Localization determines the robot’s global position, xi ∈X,
with respect to a world coordinate frame. Teammate De-
tection outputs a Boolean value, ϱi, to indicate if a team-
mate is observed within ds. During exploration, the follow-
ing information is exchanged between robots within ds, βi =
[{gj}t−1
j∈I′, {xj}t
j∈I′, {gj}t
j∈I′, {mj}t
j∈I′], where I′ denotes the
list of teammates. This exchange includes the observed team-
mate’s previous exploration goal, {gj}t−1
j∈I′, current position,
{xj}t
j∈I′, current exploration goal, {gj}t
j∈I′, and local map,
{mj}t
j∈I′. For unobserved robots in the team at t, βi includes
the last observation of these robots, and thus remains unchanged.
Mapping performs both mapping and map merging. Each robot
updates its local map, mi ∈ℳ, and the area explored, |Ei|,
using its sensors. A map describes a four channel image con-
sisting of binary feature maps for the explored space, obstacles,
observed robot positions, and goal candidates. Local maps are
mergedwhenrobots arewithinds toupdatetheexploredregions.
A global map, ℳ, is generated for centralized training, by
merging all mi at each t.
The Goal Extraction submodule uses mi, and xi, to cluster
frontier locations into a set of goal candidates, 𝒢i. The number
of goal candidates available to each robot, |𝒢i|, is dependent on
the environment size |X| team size |I| and sensing range ds, and
is described by a logarithmic relationship:
4 log
	 
|X|
2ds + 1

+ |I| , where (2ds + 1) ≤

|X|.
(3)
Eq. (3) ensures the minimum of |𝒢i| is equal to |I| to provide
each robot with a unique location to explore. Increasing |X| and
|I| result in increasing |𝒢i|, where the Euclidean distance be-
tween each goal candidate, gn ∈𝒢i, is maximized to provide a
set of spatially distributed goals. Conversely, an increasing ds,
decreases |𝒢i|, to reduce overlap of sensor coverage within the
environment. During exploration, 𝒢i is updated to account for
new exploration goals based on the explored map, mI, at each⃗
τ.
The outputs of the Macro Observation submodules are
combined to create the individual macro observation, zi =
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 4

TAN et al.: DEEP REINFORCEMENT LEARNING FOR DECENTRALIZED MULTI-ROBOT EXPLORATION WITH MACRO ACTIONS
275
⟨xi, ϱi, βi, mi, |Ei|, 𝒢i⟩, and the joint macro observation,⃗z =
⟨{xi}i∈I, {ϱi}i∈I, {βi}i∈I, ℳ, |E|, {𝒢i}i∈I⟩.⃗z and zi are
sent to the Centralized Exploration Policy and Decentralized
Exploration Policy, respectively, for macro action selection.
2) Centralized Exploration Policy (CEP): The CEP is
approximated using Deep Double Recurrent Q Networks
(DDRQN), which includes an estimation, Q, and a target net-
work, Q′, in its update rule [33]:
Q (δ, a) ←Q (δ, a) + α [R + γQ′ (δ′, a∗) −Q (δ′, a)] ,
(4)
where a∗= argmaxQ(δ′, a′), α is the learning rate, γ is the
discount factor, and δ denotes the observation history.
To generalize to unseen environments without the availability
of pre-deﬁned spatial task locations and execution sequences,
we introduce the ﬁrst macro action planner that learns the
spatial context of high-level robot tasks and environment con-
ﬁgurations. Namely, MADE-Net utilizes a novel MFE network
with convolutional layers to extract spatial invariant features
from ℳfor decentralized planning. The MFE includes three
convolutional layers (C1-C3) followed by F1 and F2, which
are fully connected layers (FCLs). The remaining observations,⃗
z/{ℳ}, are encoded by the FCL, F3. A concatenation layer,
CONCAT, combines the multi-modal observations from F3 and
the MFE. The combined features are passed through a FCL, F4,
and a Long Short Term Memory (LSTM) layer to learn temporal
features from past observations and actions to account for the
spatial correlation between robot teammate intentions and the
environment. F5-6 are used to learn a non-linear combination
of temporal features, whose outputs are the Q values for each
permutation of joint macro actions.
The joint macro action space of the team is represented by
M = {Mi}i∈I,whereMi = [m1, m2, m3, m4]i denotestheset
of macro actions for each robot i. Each macro action in Mi nav-
igates the robot to the corresponding exploration goal candidate
in𝒢.Thus,m1,describesatuple,⟨βm, ℐm, πm⟩,wheretheinitial
condition, ℐm, consists of all free space within the environment.
The termination condition, βm, happens when the robot arrives
at the intended goal location, or when a teammate is detected
during the execution of the macro action. The low-level policy,
πm, is used in the Navigation Controller module, to generate
primitive actions based on primitive observations. The selected
joint macro action,⃗m, is sent to the Navigation Controller for
execution in the centralized environment.
3) Decentralized Exploration Policy (DEP): The DEP also
uses DDRQN and shares the same architecture as CEP, but
differs in layer dimensions for F3, CONCAT, F4-6, to account
for the smaller observation and action space. The mi selected
by the DEP is executed by the Navigation Controller in the
decentralized environment.
4) Policy Optimization: The objective of the Policy Opti-
mization module is to train both the CEP and DEP simultane-
ously. This is completed with a Centralized and Decentralized
Loss function, Reward Function, and an Experience Replay
submodule.
Centralized and Decentralized Loss Function: The Central-
ized Loss function, L(φ), is deﬁned as [17]:
E
⎡
⎣
⎛
⎝r + γQ′
φ

δ′, arg max
−→
m′
Qφ

δ′, −→
m′|⃗mud
−Qφ (δ,⃗m)
⎞
⎠
2⎤
⎦,
(5)
where Qφ and Q′
φ are the estimation and target network of CEP,
respectively. r denotes the team reward. δ and δ′ are the current
and next joint macro observation history while⃗m and −→
m′ are
the current and next joint macro action.⃗mud denotes the status
of macro actions from robot’s whose macro actions have not
terminated. The Decentralized Loss function, L(θi), is deﬁned
as [17]:
E
⎡
⎢⎣
⎛
⎝ri + γQ′
θi

δ′
i,

arg max⃗
m′ Qφ

δ′,⃗m′|⃗mud
i

−Qθi (δi, mi)
⎞
⎠
2⎤
⎥⎦
i∈I
, (6)
where Qθi and Q′
θi are the estimation and target network of
DEP for robot i. ri is the robot’s reward and δi and δ′
i are
the current and next individual macro observation history. The
Decentralized Loss function uses Qφ from CEP to select⃗m′,
where the individual macro action, mi ∈⃗m′, for robot i becomes
the target action. As a result, the Decentralized Loss function
incorporates action selection from the CEP; which enables the
DEP to account for their teammates’ intentions using central-
ized information during training, without direct information
exchange during execution.
Reward Function: Rewards are designed to encourage robots
to maximize the joint area explored while minimizing local
interactions, distance traveled, and time to completion. Local
interactions are deﬁned when two or more robots are within ds
sensing range. Rewards for individual robots (ri), and the team
(r) are:
ri =
⎧
⎪
⎪
⎨
⎪
⎪
⎩
−(ct
i ∩Et
i) ,
each t
(ct
i ∩U t
i ) ,
each t
−(1/5 ∗eρ)0.5,
ρ = [2, 7]
−15,
ρ > 7
,
(7)
r =
⎧
⎪
⎪
⎨
⎪
⎪
⎩
−(Ct ∩Et) ,
each t
(Ct ∩Ut) ,
each t
−1,
each t
+100,
scomplete
,
(8)
ct
i denotes the set of cells within ds, at t for robot i. Each
robot receives a negative reward for every observed cell in the
explored set Et
i and a positive reward in the unexplored set U t
i .
ρ denotes a count of consecutive local interactions where an
exponentially increasing negative reward is given to all robots
within ds, between ρ of 2 and 7, up to a maximum of −15.
Local interactions enable robots to exchange information for
coordination (ρ < 2); while prolonged interactions (ρ > 7) can
lead to conﬂicts such as collisions and/or deadlocks [7]. Ct
denotes the set of cells observed by the entire team at t, while
Et and Ut are the set of jointly explored and unexplored cells.
The team receives a positive/negative reward for every cell
that is previously unobserved/observed, respectively. A negative
reward is given at each t to minimize the total exploration
timesteps, while a reward of +100 is assigned at terminal state,
scomplete, to encourage cooperation.
Experience Replay and Parallel Environments: Two environ-
ments with separate teams of robots are used to train the CEP
and DEP in parallel [17]. In both environments robots collect
experiences deﬁned by ⟨zi, mi, z′
i, ri ⟩, and ⟨⃗z,⃗m,⃗z′, r ⟩, in the
decentralized and centralized environments, respectively, and
store them in the Experience Replay buffer at each t. To address
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 5

276
IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023
the challenge of communication dropouts, we introduce a CSP
which is sampled from a uniform distribution, p ∼U(0, 1),
during centralized training within the decentralized environ-
ment. The CSP is used to determine the probability of robots
within ds updating their observation vectors with βi to learn
communication invariant features from decentralize robot ex-
periences with missing teammate information. Thus, the DEP
learns to implicitly account for teammate intentions in an end-to-
end manner by using communication invariant features and joint
macro actions from the CEP, Eq. (5). ϵ −greedy with a linear
decay rate is incorporated to expose the DEP to cooperative
robot actions that have a higher likelihood of occurring in the
CEP’senvironmentduringtraining.Amini-batchofexperiences
is uniformly sampled from the Experience Replay during policy
updates [34].
5) Navigation Controller: The Navigation Controller mod-
ule executes primitive robot navigation actions to complete
the selected macro action. However, multiple robots navigat-
ing within a shared space must consider each other’s actions
to avoid local conﬂicts [35]. This problem is addressed by:
1) negatively rewarding local interactions between robots for
prolonged periods, and 2) incorporating spatial-temporal A∗
[36] to consider the spatial conﬁguration of the environment
as well as the temporal aspects of nearby robot trajectories to
resolve deadlock scenarios through prioritized planning. The
path is executed by the Low-Level Controller which generates
primitive directional actions based on the robot’s drive system
and the cell occupancy feedback from the Sensor module until
the macro action termination condition is met.
IV. TRAINING
MADE-Net was trained in parallel 20 × 20 m2 grid world
environments with 1 m × 1 m cells, using two separate robot
teams controlled by the CEP and DEP, respectively. At the start
of each episode, robot teams of three are spawned randomly in
environments with obstacle densities between 40% to 60%, to
incorporate a variety of cluttered scenes. Each robot has a ds
of four cells based on its LoS, while an episode ends when the
environment is fully mapped by the team.
The MFE network’s kernel size, stride, and output channel for
C1, C2, and C3 are (4, 2, 8), (3, 2, 16), and (2, 2, 16), respectively.
F1 and F2 include 32 and 10 neurons each. The CEP and DEP
has 128, and 64 neurons, respectively, in layers F3, CONCAT,
F4-5. Both policies’ LSTM layer has a hidden state size of 64.
Since there are four macro actions available per robot, F6 in the
CEP and DEP includes 64 and 4 neurons, respectively. Each
layer except the output layer utilizes the leaky rectiﬁed linear
units activation function.
The training was conducted on an AMD Ryzen Threadripper
3960X, 128 Gb RAM, for over 350 hours. A discount factor γ of
1 and an experience batch size of 16 were used. Fig. 2 presents
the team reward and the number of steps to complete exploration
for each episode with an exponential weighted moving average
of 0.9 during training. MADE-Net was able to converge within
250,000 episodes.
V. SIMULATED EXPERIMENTS
The simulated experiments include: 1) a comparison study
to evaluate the performance of MADE-Net in 2D grid world
Fig. 2.
Team reward (left), and the number of steps (right) during training with
an exponential weighted moving average factor of 0.9.
Fig. 3.
10 randomly generated 20 × 20 grid world environments with increas-
ing clutter. Obstacles are black, and free spaces are white. Yellow cells represent
the four starting team positions for each trial.
environments with varying CSPs, and 2) a scalability study in
3D environments with varying team and environment sizes.
A. Comparison Study
We evaluate MADE-Net’s performance against classical and
DRL exploration methods with respect to: 1) computation time
(CT), 2), total number of steps (TNS), 3) total travel distance
(TTD), 4) number of local interactions (NOLI), 5), objective
function value (OFV), Eq. (1), and 6) exploration rate.
1) Cluttered Environment: Ten 20 × 20 unseen grid envi-
ronments were randomly generated with increasing degrees of
clutter to investigate spatial distribution within robot coordina-
tion, Fig. 3.
2) Mobile Robots: Teams of three robots were deployed
where each cell within each robot’s ds had a 10% probability
of not being observed. Each robot also had a movement success
probability of 90% in arriving at its desired cell to account for
motion uncertainty.
3) Communication Dropout: Communication dropouts are
represented by the failure of robots within ds to exchange
information for a duration of 7 timesteps. In these experiments
0%, 50%, 80%, and 100% CSP were considered. During com-
munication dropout, robots are still able to observe teammate
positions.
4) Procedure: Four trials were conducted with four different
initial team positions at the map corners shown in Fig. 3, for
a total of 240 trials. A trial ends when the team has ﬁnished
exploring the environment or a maximum timestep of 300 is
reached. All 240 trials are repeated for each CSP for a total of
960 trials.
5) Comparison Methods: MADE-Net was compared against
3 classical primitive methods and 2 DRL methods: one primitive
and one macro.
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 6

TAN et al.: DEEP REINFORCEMENT LEARNING FOR DECENTRALIZED MULTI-ROBOT EXPLORATION WITH MACRO ACTIONS
277
Fig. 4.
Averages across all trials across communication success probabilities
of0%,50%,80%and100%for:(a)totalnumberofsteps,(b)totaltraveldistance,
(c) number of local interactions, and (d) objective function values.
Nearest Frontier Approach (NF): The NF method [37]
used a naïve strategy to visit the nearest frontier location from
the robot’s current position. Coordination is achieved through
sharing local maps with neighboring robots.
Utility-Based Approach (UB): The UB method [25] utilized
a utility function to incorporate information gain, distance cost,
and a coordination factor to encourage spatial distribution during
exploration.
Planning-Based Approach (PB): The PB method used a
Dec-MDP for online planning [7] to directly account for com-
munication dropout by predicting teammate states based on the
last observed position and the timesteps elapsed. PB was adapted
here to make use of square grids.
Primitive Action DRL Approach (DME-DRL): The DME-
DRL [13] method used CTDE and MADDPG to learn robot co-
ordination with primitive directional actions. Local information
(teammate positions, maps) was exchanged when robots were
within ds.
Macro Action DRL Approach (MADE-Net-DT): MADE-
Net-DT is a variant of MADE-Net with only decentralized
training to investigate any performance difference in the learned
policy.
6) Results: It took approximately 44s to complete 40 trials
for MADE-Net and MADE-Net-DT, 73s for DME-DRL, 67s for
NF, 116s for UB, and 2,040s for PB. PB had the longest CT as
it required online value iteration, while all DRL-based methods
only required a forward network pass for action selection.
The results for all methods across the four CSPs with respect
totheaverageTNS,TTD,NOLI,andOFV,areshowninFig.4.In
general, for 100% CSP, MADE-Net had the lowest average TNS
(45), TTD (154m), NOLI (7), and highest average OFV (82)
compared to the other methods, showing its ability to achieve
better spatial distribution. Conversely, the PB and UB methods
had a higher TNS (65 and 72) and TTD (271 m and 293 m) com-
pared to MADE-Net as they prioritize high-reward states/goals
Fig. 5.
Average percent exploration across all trials for (a) 100% communi-
cation success, and (b) 0% communication success.
early during the exploration, resulting in redundant coverage to
visit previously unexplored cells. The NF method did not have a
mechanism to distribute the robot team; therefore, robots stayed
close together during exploration as evident by an average NOLI
of 48 per trial. Using the Friedman Test, a statistically signiﬁcant
difference (p < 0.0001) was found for each metric across all
CSPs. Post-hoc analysis using Wilcoxon Signed-rank tests with
Bonferroni correction of αrevised = 0.001, showed a statistical
difference (p < 0.001) between MADE-Net and each classical
method.
For the DRL methods, both DME-DRL and MADE-Net-DT
yielded a higher average TNS (68 and 53), TTD (268 m and
183 m), and NOLI (35 and 13), and lower OFV (62 and 73) com-
paredtoMADE-Net. DME-DRL’s lower performanceis duetoit
only using locally exchanged maps to plan in the primitive action
space, without considering robot intentions. Its reward function
also does not explicitly punish local robot interactions, resulting
in reduced spatial distribution during exploration. Furthermore,
nearby robots received similar initial observations, which led to
exploration of overlapping regions. MADE-Net-DT did not de-
grade as much as the other methods did compared to MADE-Net
in terms of the TNS, and OFV. This is due to MADE-Net-DT
also using macro actions to plan directly in the exploration
goal space similar to MADE-Net. A statistically signiﬁcant
difference (p < 0.001) was determined between MADE-Net,
and both DME-DRL and MADE-Net-DT for all performance
metrics across all CSPs using post-hoc Wilcoxon Signed-rank
tests with Bonferroni correction of αrevised = 0.001.
As the CSP decreases from 100% to 0%, MADE-Net main-
tained better performance compared to the benchmark methods.
In particular, MADE-Net was able to outperform MADE-Net-
DT as it was able to implicitly account for teammate intentions
during communication dropouts, by using communication in-
variantfeaturesandcentralizedexperiencesduringtraining.This
is evident as the trend in the variances for average TNS, TTD,
NOLI and OFV across all CSPs suggests that the performance of
MADE-Net-DT was more affected by communication dropouts
compared to MADE-Net. Similarly, the classical methods ex-
perienced increasing TNS and TTD with decreasing CSP as:
1) NF and UB methods required explicit information exchange
for coordination, and 2) the cluttered environment forced robots
to suddenly change their intentions during exploration; thereby,
making it difﬁcult for the PB method to effectively account for
teammate intentions.
Fig. 5 presents the average percent exploration of the en-
vironments with respect to the distance traveled across all
trials for 100% and 0% CSP. At 100% CSP, primitive plan-
ners degrade the most after 80% explored while MADE-Net
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 7

278
IEEE ROBOTICS AND AUTOMATION LETTERS, VOL. 8, NO. 1, JANUARY 2023
Fig. 6.
Multi-robot exploration simulation environment, (a) cluttered, unstruc-
tured environment with varying obstacles, b) wheeled differential drive robot
with stereo camera, (c) bird’s eye view of a 60 × 60 m2 environment set-up,
and the robot team initial positions, top right (TR), middle (M), and bottom left
(BL).
achieved a lower distance traveled throughout all percentages
explored, as MADE-Net was trained to prioritize both distances
traveled and coverage. This is advantageous for time sensitive
exploration tasks such as SAR missions, where it is critical to
cover a large area early in the exploration [38]. When consid-
ering 0% CSP, MADE-Net experienced minimal degradation
in terms of travel distance compared to all benchmark meth-
ods, further demonstrating its robustness against communication
dropout.
B. Scalability Study
We evaluated MADE-Net’s performance in terms of explo-
ration time (ET), for increasing environment and team sizes. The
experiments were conducted in realistic 3D simulated cluttered,
unstructured, environments in Gazebo using the Robot Operat-
ing System (ROS) framework.
1) Environment and Mobile Robot Setup: Four environments
with sizes of 20 × 20 m2, 30 × 30 m2, 40 × 40 m2, and
60 × 60 m2 were randomly generated with obstacles including
bookshelves, garbage bins, and cylindrical objects to create an
unstructured environment with narrow passageways, dead-ends,
and sharp turns, Fig. 6(a). The goal was to investigate MADE-
Net’s ability to maintain spatial distribution in challenging clut-
teredenvironmentsofvaryingsizesandwithdifferentrobotteam
sizes.
Teams of 2 to 6 mobile robots with non-holonomic differ-
ential drive systems, Fig. 6(b), were deployed. Onboard sen-
sors included a stereo camera, an inertial measurement unit
(IMU) and wheel encoders for mapping, obstacle avoidance
and localization. For each environment and team size combi-
nation, a separate MADE-Net model was trained to account
for differences in the observation and action spaces. As the
joint observation and action space increases with environment
and robot team size, training convergence scales proportionally.
Simultaneous localization and mapping was achieved using
Real Time Appearance-based Mapping (RTAB-Map) [39]. The
outputofRTAB-Mapisanoccupancygridmap,whereeachpixel
value represents an occupancy probability. The pixel map was
discretizedinto1×1mcells,whereacellisconsideredoccupied
when more than 25% of its pixels have an occupancy probability
> 65%. The resultant binary occupancy grid map was used by
MADE-Net for exploration goal selection. Each robot used a
local Timed Elastic Band Planner (TEB) [40] to account for:
1) navigation among dynamic obstacles by predicting nearby
teammates’ motions with a constant velocity model to avoid
Fig. 7.
Average exploration time for each environment and team size.
collisions, and 2) the non-holonomic constraint by restricting the
mobile robot’s lateral velocity to zero during path optimization.
2) Procedure: Three trials were conducted with initial team
locations in bottom left (BL) corner, top right (TR) corner, and
middle (M) of environment, for each environment and team size
conﬁguration, for a total of 60 trials, e.g., Fig. 6(c).
3) Results: Fig. 7 presents the average total ET for each
team and environment size. Overall, the total ET decreased
with increasing team size as a result of the increase in joint
area coverage. However, as team sizes increased, the individual
robots spent more time navigating between exploration goals
in order to avoid collisions with teammates. Therefore, at some
point increasing the robot team size will stop having an effect on
reducing the ET. A Friedman Test showed a statistically signiﬁ-
cant difference in ET for all team sizes across each environment
size (p < 0.05). However, post-hoc analysis using Wilcoxon
Signed-Rank tests showed no statistical difference (p > 0.05)
between team sizes of 4 and 5 robots, 5 and 6 robots, and 4
and 6 robots in
20 × 20 m2, 40 × 40 m2, and 60 × 60 m2
environments. In the 30 × 30 m2 environment, no statistical
difference was found between 5 and 6 robots (p > 0.05). In
general, MADE-Net was able to maintain spatial distribution
with increasing team and environment sizes. A video of our
MADE-Net approach in cluttered environments with both vary-
ing CSPs and team and environment sizes is presented on our
YouTube channel at https://youtu.be/iTzPRoOS3Q0.
VI. CONCLUSION
In this letter, we present a novel macro action based DRL
planner for decentralized multi-robot exploration in cluttered
and unstructured environments with communication dropouts.
MADE-Net learns robot coordination through centralized train-
ing while using only local perception for decentralized explo-
ration execution. During communication dropouts, teammate
intentions are implicitly considered via the hidden states of the
decentralized exploration policy as a property of the resultant
macro action. Simulated experiments showed our MADE-Net
method had a better overall performance with various degrees of
communication dropouts when compared to classical and DRL
methods. A scalability study demonstrated MADE-Net’s ability
to scale to both increasing team and environment sizes. Future
work includes: 1) extending the proposed MFE to use pixel
values from maps in order to account for arbitrary environment
sizes, and 2) integrating MADE-Net with a physical robot team
for testing in real-world environments.
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 


## PDF page 8

TAN et al.: DEEP REINFORCEMENT LEARNING FOR DECENTRALIZED MULTI-ROBOT EXPLORATION WITH MACRO ACTIONS
279
REFERENCES
[1] W. Burgard, M. Moors, D. Fox, R. Simmons, and S. Thrun, “Collaborative
multi-robot exploration,” in Proc. IEEE Int. Conf. Robot. Automat., 2000,
pp. 476–481.
[2] C. Amato, G. Konidaris, G. Cruz, C. A. Maynor, J. P. How, and L. P.
Kaelbling, “Planning for decentralized control of multiple robots under un-
certainty,” in Proc. IEEE Int. Conf. Robot. Automat., 2015, pp. 1241–1248.
[3] Y. Liu and G. Nejat, “Multirobot cooperative learning for semiautonomous
control in urban search and rescue applications,” J. Field Robot., vol. 33,
no. 4, pp. 512–536, 2016.
[4] N. Seenu, R. M. Kuppan Chetty, M. M. Ramya, and M. N. Janardhanan,
“Review on state-of-the-art dynamic task allocation strategies for multiple-
robot systems,” Ind. Robot., vol. 47, no. 6, pp. 929–942, 2020.
[5] M. Geng, X. Zhou, B. Ding, H. Wang, and L. Zhang, “Learning to coop-
erate in decentralized multi-robot exploration of dynamic environments,”
in Proc. Int. Conf. Neural Inf. Process., 2018, pp. 40–51.
[6] M. Geng, K. Xu, X. Zhou, B. Ding, H. Wang, and L. Zhang, “Learning
to cooperate via an attention-based communication neural network in
decentralized multi-robot exploration,” Entropy, vol. 21, no. 3, 2019,
Art. no. 294.
[7] L. Matignon, L. Jeanpierre, and A. I. Mouaddib, “Coordinated multi-
robot exploration under communication constraints using decentralized
Markov decision processes,” in Proc. AAAI Conf. Artif. Intell., 2012,
pp. 2017–2023.
[8] P. Hernandez-Leal, B. Kartal, and M. E. Taylor, “A survey and critique of
multiagent deep reinforcement learning,” Auton. Agents Multi-Agent Syst.,
vol. 33, no. 6, pp. 750–797, 2019.
[9] K. Zhang, F. Niroui, M. Ficocelli, and G. Nejat, “Robot navigation of envi-
ronments with unknown rough terrain using deep reinforcement learning,”
in Proc. IEEE Int. Symp. Saf. Secur. Rescue Robot., 2018, pp. 1–7.
[10] H. Hu, K. Zhang, A. H. Tan, M. Ruan, C. Agia, and G. Nejat, “A sim-
to-real pipeline for deep reinforcement learning for autonomous robot
navigation in cluttered rough terrain,” IEEE Robot. Automat. Lett., vol. 6,
no. 4, pp. 6569–6576, Oct. 2021.
[11] F. Niroui, K. Zhang, Z. Kashino, and G. Nejat, “Deep reinforcement
learning robot for search and rescue applications: Exploration in un-
known cluttered environments,” IEEE Robot. Automat. Lett., vol. 4, no. 2,
pp. 610–617, Apr. 2019.
[12] Z. Chen, B. Subagdja, and A. H. Tan, “End-to-end deep reinforcement
learning for Multi-agent collaborative exploration,” in Proc. IEEE Int.
Conf. Agents, 2019, pp. 99–102.
[13] D. He, D. Feng, H. Jia, and H. Liu, “Decentralized exploration of
a structured environment based on multi-agent deep reinforcement
learning,” in Proc. IEEE 26th Int. Conf. Parallel Distrib. Syst., 2020,
pp. 172–179.
[14] H. Zhang, J. Cheng, L. Zhang, Y. Li, and W. Zhang, “H2GNN:
Hierarchical-hops graph neural networks for multi-robot exploration in
unknown environments,” IEEE Robot. Automat. Lett., vol. 7, no. 2,
pp. 3435–3442, Apr. 2022.
[15] R. S. Sutton, D. Precup, and S. Singh, “Between MDPs and semi-MDPs:
A framework for temporal abstraction in reinforcement learning,” Artif.
Intell., vol. 112, no. 1/2, pp. 181–211, 1999.
[16] Y. Xiao, J. Hoffman, and C. Amato, “Macro-action-based deep multi-
agent reinforcement learning,” in Proc. Conf. Robot Learn., 2020,
pp. 1146–1161.
[17] Y. Xiao, J. Hoffman, T. Xia, and C. Amato, “Learning multi-robot de-
centralized macro-action-based policies via a centralized Q-net,” in Proc.
IEEE Int. Conf. Robot. Automat., 2020, pp. 10695–10701.
[18] C. Stachniss, Ó. M. Mozos, and W. Burgard, “Efﬁcient exploration of
unknown indoor environments using a team of mobile robots,” Ann. Math.
Artif. Intell., vol. 52, pp. 205–227, 2008.
[19] R. Zlot, A. T. Stentz, M. B. Dias, and S. Thayer, “Multi-robot exploration
controlledbyamarketeconomy,”inProc.IEEEInt.Conf.Robot.Automat.,
2002, pp. 3016–3023.
[20] Z. Yan, N. Jouandeau, and A. A. Cherif, “Multi-robot decentralized explo-
ration using a trade-based approach,” in Proc. Int. Conf. Inform. Control
Automat. Robot., 2011, pp. 99–105.
[21] D. Fox, J. Ko, K. Konolige, B. Limketkai, D. Sschulz, and B. Stewart,
“Distributed multi-robot coordination for area exploration and mapping,”
Robot. Auton. Syst., vol. 54, no. 12, pp. 945–955, 2006.
[22] Y. Mei, Y. H. Lu, C. S. G. Lee, and Y. C. Hu, “Energy-efﬁcient mobile robot
exploration,” in Proc. IEEE Int. Conf. Robot. Automat., 2006, pp. 505–511.
[23] A. D. Haumann, K. D. Listmann, and V. Willert, “DisCoverage: A new
paradigm for multi-robot exploration,” in Proc. IEEE Int. Conf. Robot.
Automat., 2010, pp. 929–934.
[24] R. Simmons, D. Apfelbaum, W. Burgard, and D. Fox, “Coordination for
multi-robot exploration and mapping,” in Proc. Conf. Innov. Appl. Artif.
Intell., 2000, pp. 852–858.
[25] R. G. Colares and L. Chaimowicz, “The next frontier: Combining infor-
mation gain and distance cost for decentralized multi-robot exploration,”
in Proc. ACM/SIGAPP Symp. Appl. Comput., 2016, pp. 268–274.
[26] C. Stachniss, Ó. M. Mozos, and W. Burgard, “Speeding-up multi-robot
exploration by considering semantic place information,” in Proc. IEEE
Int. Conf. Robot. Automat., 2006, pp. 1692–1697.
[27] A. Bautin, O. Simonin, and F. Charpillet, “MinPos: A novel frontier
allocation algorithm for multi-robot exploration,” in Proc. Int. Conf. Intell.
Robot. Appl., 2012, pp. 496–508.
[28] M. B. Dias, R. Zlot, N. Kalra, and A. Stentz, “Market-based multi-
robot coordination: A survey and analysis,” Proc. IEEE, vol. 94, no. 7,
pp. 1257–1270, Jul. 2006.
[29] M. Otte, M. J. Kuhlman, and D. Sofge, “Auctions for multi-robot task al-
location in communication limited environments,” Auton. Robots, vol. 44,
pp. 547–584, 2020.
[30] W. Burgard, M. Moors, C. Stachniss, and F. Schneider, “Coordinated
multi-robot exploration,” IEEE Trans. Robot., vol. 21, no. 3, pp. 376–386,
Jun. 2005.
[31] K. Arulkumaran, M. P. Deisenroth, M. Brundage, and A. A. Bharath, “A
brief survey of deep reinforcement learning,” IEEE Signal Process. Mag.,
vol. 34, no. 6, pp. 26–38, Nov. 2017.
[32] C. Amato, G. Konidaris, L. P. Kaelbling, and J. P. How, “Modeling and
planning with macro-actions in decentralized POMDPs,” J. Artif. Intell.
Res., vol. 64, pp. 817–859, 2019.
[33] M. Hausknecht and P. Stone, “Deep recurrent q-learning for partially
observable MDPs,” in Proc. AAAI Fall Symp., 2015, pp. 29–37.
[34] V.Mnihetal.,“Human-levelcontrolthroughdeepreinforcementlearning,”
Nature, vol. 518, no. 7540, pp. 529–533, 2015.
[35] C. Wei, K. V. Hindriks, and C. M. Jonker, “Multi-robot cooperative
pathﬁnding: A decentralized approach,” in Proc. Int. Conf. Ind. Eng. Other
Appl. Appl. Intell. Syst., 2014, pp. 21–31.
[36] W. Wang and W. B. Goh, “Multi-robot path planning with the spatio-
temporal A∗algorithm and its variants,” in Proc. Int. Conf. Auton. Agents
Multiagent Syst., 2011, pp. 313–329.
[37] B. Yamauchi, “Frontier-based exploration using multiple robots,” in Proc.
2nd Int. Conf. Auton. Agents, 1998, pp. 47–53.
[38] B. Siciliano and O. Khatib, Springer Handbook of Robotics. Berlin,
Germany: Springer, 2008.
[39] M. Labbé and F. Michaud, “RTAB-map as an open-source lidar and
visual simultaneous localization and mapping library for large-scale and
long-term online operation,” J. Field Robot., vol. 36, no. 2, pp. 416–446,
2019.
[40] C. Rosmann, W. Feiten, T. Wosch, F. Hoffmann, and T. Bertram, “Efﬁcient
trajectory optimization using a sparse model,” in Proc. Eur. Conf. Mob.
Robot., 2013, pp. 138–143.
Authorized licensed use limited to: The University of Toronto. Downloaded on December 09,2022 at 15:41:06 UTC from IEEE Xplore.  Restrictions apply. 
