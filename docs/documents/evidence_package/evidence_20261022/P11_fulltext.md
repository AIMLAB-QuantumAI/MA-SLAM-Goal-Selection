## PDF page 1

1
Scalable Bi-level Reinforcement Learning for
Multi-robot Coverage Path Planning in
Unseen Environments with Obstacles
Changsheng Qu, Gangyan Xu, Member, IEEE, Pengfu Wan
Abstract—Multi-robot Coverage Path Planning (MCPP) is a
foundational problem in many real-world applications, including
robot-based disaster assessment, crop harvesting, infrastructure
monitoring, etc. Despite recent advancements in solving MCPP,
they suffer from low efficiency in facing large-scale complex
scenarios, that cannot well cope with time-sensitive scenarios.
Resource constraints and environmental diversity further com-
plicate the problem in unseen environments. To address these
issues, a novel Bi-level Reinforcement Learning (BiRL) algorithm
is proposed for MCPP in the environments with different map
sizes, obstacle densities, and robot numbers without fine-tuning.
It decomposes MCPP into two coupled optimization problems,
not only to simplify the problem, but also improve its scalability.
The upper-level leverages a Graph Convolutional Network (GCN)
and Gated Recurrent Unit (GRU) to assign temporary goals to
robots. The lower-level path planner guides each robot’s move-
ments based on the assigned goals and filtered environmental
information. This bi-level structure is optimized by two distinct
but mutual effected reinforcement learning algorithms, and a
sequential asynchronous training strategy is designed to stable the
training process. The experiment results show that our algorithm
outperforms the state-of-the-art methods and demonstrate the
advantages of the bi-level framework and training strategy.
Model training was conducted within a standardized experimen-
tal framework. A margin of improvement exceeding 6% in mean
coverage rate was achieved by the proposed method compared
with state-of-art baselines. Furthermore, superior performance is
consistently maintained across map scales ranging from 5 × 5 to
45×45, obstacle densities from 20% to 80%, and robot numbers
from 2 to 8 without further fine-tuning.
Index Terms—Multi-robot coverage path planning, bi-level
reinforcement Learning, scalable algorithm, sequential asyn-
chronous training strategy.
I. INTRODUCTION
C
OVERAGE Path Planning (CPP) is one of the fundamen-
tal optimization problems in robotics, which focuses on
designing the path of robot to explore the entire area of interest
[1]. As an important variant of CPP, Multi-robot CPP (MCPP)
This work is supported by the National Natural Science Foundation of
China (72174042), the Environment and Conservation Fund (55/2023), the
Natural Science Foundation of Guangdong Province (2023A1515011402), the
Science and Technology Innovation Commission of Shenzhen Municipality
(JCYJ20230807140406013). (Corresponding Author: Gangyan Xu)
Changsheng Qu and Pengfu Wan are with Department of Aeronautical
and Aviation Engineering, The Hong Kong Polytechnic University. (Email:
changshengstu.qu@connect.polyu.hk, pengfu.wan@connect.polyu.hk)
Gangyan Xu is with Department of Aeronautical and Aviation Engineering,
The Hong Kong Polytechnic University, and with The Hong Kong Polytechnic
University Shenzhen Research Institute. (Email: gangyan.xu@polyu.edu.hk)
Copyright (c) 2026 IEEE. Personal use of this material is permitted.
However, permission to use this material for any other purposes must be
obtained from the IEEE by sending a request to pubs-permissions@ieee.org.
has attracted many attentions, which could cope with the in-
creasing demands of large-scale and time-sensitive tasks, such
as crop harvesting [2]–[4], monitoring [5], disaster assessment
[6], search and rescue [7], and geophysical surveys [8]. Many
effective solution methods have been developed for MCPP,
including exact optimal methods [9], approximation optimal
methods [10]–[12], and heuristics methods [13]–[16]. These
methods provide valuable foundations and benchmarks for
solving the MCPP, and have been applied in many scenarios.
However, as robots are increasingly deployed across diverse
fields, emerging scenario complexities present new challenges
that can hinder performance and reduce the effectiveness of
existing methods.
First, the application scenarios of robots are always unseen
with high diversity, requiring a zero-shot method that is adap-
tive to the differences between preparation and application.
On one hand, the target area for coverage is often chosen
randomly based on actual needs, requiring robots to operate in
unseen environments with different sizes and shapes, such as
during search and rescue operations following disasters [17].
On the other hand, the size of robot team may be limited in
different extent due to the available budget in each area. Such
diversity and temporality require the MCPP solution method
be scalable and adaptable to different scenarios.
Second, in real-world applications, obstacles frequently
exist that complicates path planning problem [18], [19]. In
MCPP, these obstacles can render the entire area non-convex,
posing technical difficulties even for CPP with a single robot
[20].
Additionally, the size, shape, position, and density
of obstacles can be totally different from experimental area,
which further complicates the development of MCPP solution
algorithms.
Third, many applications require the solutions of MCPP can
be generated efficiently, even in real-time, such as in disaster
assessment, search and rescue, etc. However, as a typical NP-
hard problem, MCPP may easily become untractable using
exact solution methods. Meanwhile, the computing time for
acceptable solution using heuristics methods may be very long
when facing large size problems, or with many robots. It is
still an open question to be addressed on how to efficiently
solve the MCPP in large-scale and complex settings.
The recent advancement of Deep Reinforcement Learning
(DRL) based methods for combinatorial optimization prob-
lems provides new promising direction, which could solve
large-scale problems, e.g., Traveling Salesman Problem (TSP),
Vehicle Routing Problem (VRP), and Pick up and Delivery
This is the Pre-Published Version.
The following publication C. Qu, G. Xu and P. Wan, "Scalable Bi-Level Reinforcement Learning for Multirobot Coverage Path Planning in Unseen Environments 
With Obstacles," in IEEE Internet of Things Journal, vol. 13, no. 17, pp. 39641-39655, 1 Sept. 2026 is available at https://doi.org/10.1109/JIOT.2026.3708006.
© 2026 IEEE. Personal use of this material is permitted. Permission from IEEE must be obtained for all other uses, in any current or future media, including 
reprinting/republishing this material for advertising or promotional purposes, creating new collective works, for resale or redistribution to servers or lists, or 
reuse of any copyrighted component of this work in other works.


## PDF page 2

2
Problem (PDP), in real-time [21]–[23]. There are also some
effective attempts of using DRL for CPP [24], [25], as well as
integrating DRL with heuristics methods to further improve
the algorithm efficiency [26]. The representative algorithm
Two Stage Coverage (TSC) [26] is set as one of baselines in
our work to show the performance in the environments with
different map sizes, obstacle densities, and robot numbers. It
is a two-stage algorithm whose upper-level goal is generated
by heuristic method and only lower level is DRL algorithm.
To address the above problems and challenges, this paper
proposes a scalable Bi-level Reinforcement Learning (BiRL)
method for MCPP. It is developed with improved scalability
that could well cope with highly different environments from
training, and could generate high-quality solutions in near real-
time. The contributions of this work lie in the following four
aspects.
1) A bi-level optimization model of MCPP is built, which
significantly reduces problem complexity and enables
efficient handling of large-scale and complex scenarios.
2) A scalable BiRL method for MCPP is developed. In the
upper-level goal generator, an integrated Graph Convo-
lutional Network (GCN) and Recurrent Neural Network
(RNN) model is introduced for the scalability of trained
strategy on different map sizes and robot numbers.
While the lower-level path planner selects movements
for each robot upon filtered environmental information
towards the goals assigned by upper-level goal generator.
3) To stabilize the training process of BiRL, the impact of
lower-level policy changes on upper-level optimization
is theoretically analyzed. Upon which, a new importance
sampling weight is designed to eliminate the extra bias
in expectation from lower-level updating. A sequential
asynchronous training strategy is further designed to
lower the distribution gap. Reducing the distribution gap
ensures a smaller estimation variance under the same
sample size [27].
4) Extensive experiments are conducted to verify the su-
periority of the proposed method, and the results can
be used as benchmarks for further studies. Besides, an
MCPP map generator is developed that could automat-
ically generate diverse scenarios for MCPP, which can
be a testbed for MCPP research.
The remainder of this paper is organized as follows. Related
works are reviewed in Section II. Section III formulates the
MCPP and Section IV proposes a scalable BiRL algorithm.
Then, results and analysis of the experimental case studies are
given in Section V. Finally, Section VI concludes the whole
paper and points out the future works.
II. RELATED WORK
A. Multi-robot Coverage Path Planning (MCPP)
MCPP has been widely studied in literature, with the
consideration of various constraints in real-world applications.
Besides works with complete environmental information, some
considered the exploration of unknown environment [28]. In
these works, information theory [29]–[31] and frontier-based
search [32] were introduced to support large-scale exploration.
Besides, some researchers considered the energy constraint or
fuel consumption of robots [33]–[35]. Meanwhile, works have
also been done in considering the execution time for time-
sensitive tasks [36].
Among all these scenarios mentioned above, the existing
methods can be summarized into three groups: exact optimal
methods, heuristic methods, and learning based methods. The
exact methods could guarantee optimal solutions at the cost of
an enormous computational resource. However, it cannot cope
with large-scale MCPP and the scenarios require time-sensitive
decisions [14], [37]. Therefore, heuristic methods are widely
used in practices, which could obtain a near-optimal solution
much more efficiently. Typical heuristics methods for MCPP
include the clustering-based heuristic method [13], the greedy
method [38], and the adaptive large neighborhood search
method [39]. These methods greatly improve the decision-
making efficiency for MCPP. For example, for a 32×32 grid
with regularly distributed obstacles, they take about 10 minutes
to find the near optimal solutions [14]. Nevertheless, such
efficiency is still unacceptable in emergency situations, which
always require near real-time decisions. To further enhance
adaptability and capacity for real-time decision-making, var-
ious of DRL methods have been proposed for MCPP [24],
[40], [41].
However, as the size of the region and number
of robots becomes larger, it is a challenge to balance the
exploration and exploitation due to escalating complexity,
which is an inherent limitation of end-to-end learning-based
methods. Some attempts have also been made in integrating
DRL and heuristic method, and developed two-stage coverage
strategies to address the above issues [26], [42]. This motivates
us to replace the heuristic layer with a DRL algorithm to
further improve exploration and adaptability. However, the
policy updating of lower-level DRL model will impact the
transition function of upper-level DRL model, leading to a
unstable training process, which has not been address in
literature before.
B. Bi-Level Reinforcement Learning (BiRL)
The origin of bi-level optimization problem has been ex-
tensively studied in operations research society, which is also
known as a typical optimization problem under Stackelberg
competition [43]. Early research primarily focused on numer-
ical methods, such as extreme point methods [44], branch-and-
bound methods [45], descent methods [46], penalty function
methods [47], etc. Among these methods, gradient-based tech-
niques have drawn a lot of attention in solving the bi-level
optimization problem because of their superiority in speed
and ability to handle high-dimensional data [48]. Through
including additional variables and integrating gradient-based
techniques into RL, BiRL is introduced as an extension
of classical DRL, which has a wide range of applications,
including reward shaping [49], [50], offline reward correction
[51], preference-based RL [52], [53], etc.
In BiRL, reward function is the core of policy optimization,
indicating the objective of problem. However, there may not
be a clear choice of the reward function in some cases, where
reward reshaping is expected to promote the training process


## PDF page 3

3
[54]. Preference-based DRL is required to learn the human
preferences with a parameterized intrinsic reward function
[52], [55], [56]. Additionally, some works concerning the
hyper-gradient have been proposed [57], [58]. Unfortunately,
despite these methods can formally model the target points
as upper-level variables, the discreteness of the target points
and the variety of the agent numbers may result in the non-
differentiability and uncertain vector length of upper-level
variables.
III. PROBLEM FORMULATION
In this section, the scenario of rapid disaster assessment
by multiple robots will be taken as an example to introduce
MCPP. Then, the general mathematical model of MCPP under
grid world will be presented.
A. Problem Description
Our research primarily focuses on the joint path planning
problem. In practical scenarios, further trajectory planning is
typically required to generate smooth trajectories based on
robot’s specific control mechanisms and kinematic character-
istics. Therefore, this work addresses a more generalized path
planning problem, which can be adapted to various platforms,
such as Unmanned Ground Vehicles (UGVs) and Unmanned
Aerial Vehicles (UAVs), after path-to-trajectory processing. In
the event of a disaster, such as an earthquake or flood, a team
of robots is deployed to conduct rapid disaster assessments
in the affected region. A fleet of UGVs or UAVs equipped
with advanced life detectors is immediately deployed to assess
the distribution of trapped individuals cooperatively within
the target region, thereby facilitating the rapid and efficient
allocation of limited rescue resources. In these time sensitive
tasks, robots must be capable of making instantaneous deci-
sions in unseen environments to save more time for subsequent
life-saving operations. In practice, numerous obstacles are
randomly distributed throughout the target region, potentially
obstructing the robots’ paths. Robots are not permitted to
traverse these obstacles, although the obstacles themselves
may need to be assessed by the robots’ sensors. The fleet size
allocated to the task may differ depending on the regional
availability of resources. In rapid disaster assessment, these
robots usually depart from a random depot and try to assess
the target region as soon as possible. To be more specifically,
the available robots for disaster assessment are expected to
maximize their joint coverage of the target region coopera-
tively within predefined time frame.
B. Mathematical Model
Without loss of generality, the target region can be repre-
sented as a grid map, as illustrated in Figure 1. It consists
of four elements: blank cells, obstacles, roads, and depot of
robots. The cells partially occupied by obstacles are treated as
obstacles cells to ensure the security of robots The effective
coverage range of sensor is modeled as a matrix centered on
a robot. Additionally, as previously mentioned, the robot path
is not allowed to pass obstacle cells, but obstacle cells should
Fig. 1. Coverage mission for disaster assessment by robots.
TABLE I
NOTATION TABLE
Parameters
Descriptions
M
The discretized map, M = B ∪Mfree
B
The set of obstacle cells in map M
Mfree
The set of accessible cells for robots
U
The set of robots, U = {U0, . . . , UN−1}
N
The quantity of robots, N = |U|
Tmax
The maximum preset time steps for search
P t
i
The path of Ui until time step t, P t
i = {q0
i , . . . qt
i}
Oq
The set of covered cells by sensor at coordinate q
SP t
i
The set of covered cells by Ui until time step t
S⃗P t
The set of covered cells by all robots until time step t
Variables
Descriptions
qt
i
The coordinate of robot Ui at time step t, qt
i = [r, c]
also be covered as other cells. It is important to note that since
all robots depart from the same depot, the free area comprising
blank cells, roads, and depot must form a connected area to
guarantee accessibility.
Since irregular and non-convex map can be transferred into
rectangles by filling obstacles, this work considers MCPP
in a rectangular grid map.
It can be represented as M =
{mrc|r
= 1, . . . , Mrow, c = 1, . . . , Mcol}, where Mrow
and Mcol represent the total number of rows and columns.
Here, M contains a set of obstacle cells B, accessible cells
Mfree = M\B for robots, and a depot cell md ∈Mfree.
The set of roads in the map are denoted as I = Irow∪Icol and
I ∈Mfree, where set Irow and Icol denote horizontal and
vertical roads. The minimum distance between two cells in
Mfree is defined as d(mrjcj, mrkck), where mrjcj, mrkck ∈
Mfree.
The set of available robots for the current MCPP
task is denoted as U = {U0, . . . , UN−1}, where N represents
the maximum available quantity. Sensors are equipped on
robots with an effective assessment range Oq, represented by
an Ol × Ol matrix centered on itself, as shown in Figure
1. The position of robot Ui at time step t is donated as
qt
i = [r, c], where i ∈{0, . . . , N −1}. Since that MCPP is
basically a path planning problem instead of a route planning
or trajectory planning problem, The action space of Ui is


## PDF page 4

4
Ai = {Au, Ad, Al, Ar, As}, representing ’up’, ’down’, ’left’,
’right’, and ’stay’, respectively. The path of Ui is represented
by P t
i = {q0
i , . . . qt
i}, ∀t ≤Tmax, where Tmax donates the
maximum preset time frame. The variable that should be
optimized is the coordinate of robot Ui at time step t, denoted
as qt
i = [r, c]. Based on the existence of path P t−1
i
, the set
of assessed cells by Ui up to time step t is represented by
SP t
i = SP t−1
i
∪Oqt
i. Therefore, the joint set of cells assessed by
all robots up to time step t is donated as S⃗P t = SN−1
i=0 (SP t
i ),
where⃗P t donates the joint path of robots. The key parameters
used throughout this paper are summarized in Table I.
To maximize the percentage of assessed cells within the
preset time frame Tmax, the robots are required to plan their
paths cooperatively. Such MCPP problem can be modeled as
follows:
min −E
|S⃗P Tmax|
|M|

(1)
s.t. |qt
i −qt−1
i
| ≤1,
(2)
qt
i ∈Mfree,
(3)
∀t < Tmax, i ∈{0, . . . , N −1},
(4)
d(mrjcj, mrkck) < |Mfree|, ∀mrjcj, mrkck ∈Mfree
(5)
where constraint (2) indicates the the path of each robot should
be connected according to available actions, while constraints
(3) represent the path can only comprising free cells in the
discretized map. Constraint (4) limits the time and quantity
of robots available for current assessment task. Constraint (5)
represents the connection property of Mfree.
IV. METHODOLOGY
To efficiently solve the above MCPP model, this section
introduces a BiRL algorithm. First, a bi-level model con-
sisting of two mutual effected decision-making process is
presented, which consists a upper-level Multi-agent Markov
Decision Processes (MMDP) and a lower-level Decentralized
Partially Observable Markov Decision Process (Dec-POMDP).
Next, the impact of lower-level policy changes on upper-
level optimization is theoretically analyzed and a sequential
asynchronous training strategy is designed to simplify the
importance sampling weight. Then, a centralized, graph-based
goal generator optimized by Proximal Policy Optimization
(PPO) algorithm is designed for the upper-level MMDP, which
is adaptive to variations in the size of the affected region and
the number of robots. Finally, a decentralized path planner
optimized by Multi-Agent PPO (MAPPO) algorithm is pre-
sented for each robot taking upper-level variable as input,
implemented in a parameter-sharing manner.
A. Bi-level Decision-making Model
In large-scale MCPP problems, the feasible solution space
for the joint path of robots⃗P t grows exponentially along with
the increasing of target region size and the number of robots.
To simplify coordination and improve efficiency in solving
MCPP, a bi-level decision-making model composed of a upper-
level MMDP and a lower-level Dec-POMDP is proposed for
solving ’where to go’ and ’how to go’ simultaneously.
1) Upper-level MMDP: The upper-level MMDP extends
the standard MDP to multi-agent setting, modeling a fully
cooperative multi-agent system where all agents collabo-
rate for the same objective. The MMDP can be defined as
a tuple: (S, {Gi}N−1
i=0 , Th, Rh, γh), containing a state space
S, a joint action space of robots⃗G = G0×, . . . , ×GN−1,
a upper-level transition function Th(s
′|s,⃗g), where⃗g
=
(g0, . . . , gN−1), gi ∈Gi donates the upper-level joint action,
a upper-level reward function R⃗π
h(s,⃗g), and a discount factor
γh.
It is important to note that both upper-level and lower-
level agents are continuously optimizing their policies. This
means the transition function T⃗π
h is influenced by the learning
lower-level joint policy⃗π from the perspective of the upper-
level agent, which distinguishes our method from existing two-
stage coverage strategies [26]. Consequently, we redefine the
upper-level transition function as T⃗π
h , which denotes that the
upper-level transition function can be effected by lower-level
joint policy⃗π. Upper-level transition function T⃗π
h and reward
function R⃗π
h are defined as follow:
T⃗π
h (s
′|s,⃗g) =
X⃗
a
"
T(s
′|s,⃗a)
N−1
Y
i=0
πi (ai|oi, gi)
#
(6)
R⃗π
h(s,⃗g) =
Z⃗
a
R(s,⃗a)
N−1
Y
i=0
πi (ai|oi, gi) d⃗a
(7)
where⃗a = (a0, . . . , aN−1), ai ∼πi(oi, gi) represents the
lower-level joint action following the lower-level agent policy.
The T and R donates the environmental transition function
and actual environmental reward function respectively. With
the upper-level policy Π(⃗g|s), the optimization objective is
defined as follows:
max
Π
EΠ,⃗π
" ∞
X
t=0
γt
hR⃗π
h
 st,⃗gt
#
(8)
The influence from the lower-level policy will be analyzed
in the following subsection.
2) Lower-level Dec-POMDP: Guided cooperatively by the
upper-level MMDP, each robot’s executor is able to make
cooperative decentralized decisions, as inspired by Zhu et
al. [26]. The Dec-POMDP can be represented by a tu-
ple: (S, {Gi}N−1
i=0 , {A}N−1
i=0 , T, Rl, {O}N−1
i=0 , γl). S donates the
state space. Different from⃗G in upper-level MMDP, the
joint action space⃗A = A0×, . . . , ×AN−1 of robots directly
influence the state of environment through the environmental
transition function T(s
′|s,⃗a). The local observation {Oi}N−1
i=0
is obtained by observation filter oi = Ωi(s, gi), where Ωi(·) is
deterministic function obtaining the matrix around robot i [26].
Similarly, Rl(s,⃗g,⃗a) and γl represent the lower-level reward
function and discount factor respectively. The optimization
objective is as follows:


## PDF page 5

5
Fig. 2. Bi-level Reinforcement Learning (BiRL) algorithm.
max⃗
π
E⃗π
" ∞
X
t=0
γt
l Rl
 st,⃗gt,⃗at
#
(9)
This integrated architecture transforms the original single-
stage decision-making process into a bi-level model, solved by
two distinct while mutual affected algorithms. The upper-level
agent determines each robot’s temporary goal (i.e., where to
go), while the lower-level agent plans path to reach it (i.e., how
to go). This model retains the complete solution space while
avoiding the complexity of end-to-end learning of coverage
strategies through problem decomposition.
B. Sequential Asynchronous Training Strategy
In order to deal with the mutual influence between the
upper-level and lower-level agents, a BiRL algorithm is pro-
posed for policy optimization, as illustrated in Figure 2. The
upper-level agent sequentially assigns goals to all available
robots using a centralized PPO algorithm and evaluates the
effectiveness of the lower-level agent’s path planning through
specially designed lower-level reward function. Meanwhile,
the lower-level agents select actions based on the goals, which
operates as a goal-oriented path planner in a decentralized
manner using the MAPPO algorithm. However, different from
simple combination of two individual algorithms, the transition
function of upper-level MMDP is affected by lower-level
policy⃗π, as discussed in section IV-A1.
Importance sampling weight has been used to correct for
the distribution mismatch between the behavior policy (old)
and the target policy (current) in PPO algorithm [59].
In
order to eliminate the extra bias in expectation from lower-
level updating and further lower the sample-based estimation
variance, a new importance sampling weight is designed firstly
for upper-level PPO, and then a sequential asynchronous train-
ing strategy is proposed to lower the distributional divergence.
Lemma 1: The new importance sampling weight designed
for upper-level PPO algorithm eliminate the extra bias in ex-
pectation imported by the difference between behavior policy
and target policy of⃗π.
Proof: It has been proved that importance sampling is able to
correct the correct the bias in expectation between the behavior
and target policies [60]. The overall probability of obtaining
a trajectory τ is represented as follow:
P(τ) = P(s0)
∞
Y
t=0
"
Π(⃗gt|st) ·
N−1
Y
i=0
πi (ai|oi, gi) · T(s
′|s,⃗a)
#
(10)
Based on Equation 6, the distribution gap from the perspec-
tive of PPO is illustrated as the following two equations:
P(τ) = P(s0)
∞
Y
t=0
Π(⃗gt|st) · T⃗π
h (st+1|st,⃗gt)
(11)
P
′(τ) = P(s0)
∞
Y
t=0
Π
′(⃗gt|st) · T⃗π
′
h (st+1|st,⃗gt)
(12)
where Π
′ and⃗π
′ represent the behavior policy. With one-step
temporal-difference error leveraged, the advantage function
of PPO is shown as Equation 13. Therefore, the importance
sampling weight is expected to correct the one-step bias from
both Π
′ and⃗π in this bi-level structure, which is designed as
Equation 14.
A⃗π
h(st,⃗gt) =Q⃗π
h(st,⃗gt) −V⃗π
h (st)
=R⃗π
h(s,⃗g) + γV⃗π
h
 st+1
−V⃗π
h
 st
(13)
w(τ) =
∞
Y
t=0
Π(⃗gt|st) · T⃗π
h (st+1|st,⃗gt)
Π
′(⃗gt|st) · T⃗π′
h (st+1|st,⃗gt)
(14)
Therefore, the additional bias in expectation imported by
lower-level policy⃗π has been eliminated by the specially
designed importance sampling weight of PPO algorithm.
However, limited sampling can also bring variance in es-
timation. To make importance sampling estimates reliable,
the required sample size must be approximately on the order
of exp(D(P||Q)), where D(P||Q) represents the divergence
between the two distributions P and Q [27]. It means that
as the divergence between the two distributions increases, the
required sample size must increase as well. Thus, to eliminate
the extra distributional divergence, a sequential asynchronous
training strategy is proposed for bi-level policy training.
Lemma 2: The sequential asynchronous training strategy
proposed in this paper lower the distributional divergence.
Reducing the distribution gap ensures a smaller estimation
variance with the same batch size [27]. The strategy is con-
ducted by freezing the lower-level policy⃗π while updating the
upper-level policy Π until Π reaches the edge of trust region
in one epoch.
Proof: Basically, the transition function ratio in Equation
14 is imported by the difference between⃗π and⃗π
′. With
sequential asynchronous training strategy proposed, the policy
parameters of⃗π
′ is fixed until Π reaches the edge of trust
region in each epoch. Then, the lower-level policy is updated
according to the sampled data before a new round of sampling.
With such training strategy, the behavior policy and target
policy of MAPPO is the same for upper-level PPO. The
importance sampling weight can be simplified to:


## PDF page 6

6
wt = Π(⃗gt|st) · T⃗π
′
h (st+1|st,⃗gt)
Π
′(⃗gt|st) · T⃗π′
h (st+1|st,⃗gt)
= Π(⃗gt|st)
Π
′(⃗gt|st)
(15)
To enforce the trust region constraint, we adopt the Clipped
Surrogate Objective proposed in PPO, which creates a lower
bound on the policy improvement [59]. This method effec-
tively discourages the policy from moving beyond the range
[1 −ϵ, 1 + ϵ] relative to the old policy.
The objective function of PPO algorithm can thus be revised
as follow:
Jh = E
h
min

wtA⃗π
′
h , clip(wt, 1 −ϵ, 1 + ϵ)A⃗π
′
h
i
(16)
where, wt = Π(⃗gt|st)
Π
′(⃗gt|st),
(17)
A⃗π
′
h (st,⃗gt) = R⃗π
′
h (s,⃗g) + γV⃗π
′
h
 st+1
−V⃗π
′
h
 st
(18)
In contrast, updating the lower-level joint policy⃗π is
straightforward, as the goal assigned to each distributed lower-
level agent can essentially be treated as constant and the
transition function is stable from the perspective of lower-
level agent. For the optimization of the lower-level policy⃗
π, MAPPO algorithm is adopted, which is an extension of
PPO for decentralized control of multi-agent systems. The
implementation details of upper-level and lower-level agent
will be discussed later.
C. Graph-based Goal Generator
As a core component of the PPO algorithm, goal generator
serves as a centralized leader for all robots. It is designed
to adapt to various factors, including grid map size and
the number of available robots.
First, the goal generator
transforms the discretized map into an undirected graph based
on the distribution of roads, where the nodes represents the
sub-areas separated by roads and the edges connect the sub-
area on each side of the road. The undirected graph enables
the upper-level agent to adapt more effectively to changes in
map size, offering advantages over the matrix format. Second,
the policy of the goal generator is optimized by centralized
PPO algorithm embedded with a GRU, sequentially generating
goals for adaptation to different number of robots. Finally, a
mask generator is proposed to filter out meaningless explo-
ration and accelerate the training process.
1) Undirected graph for goal generator: To ensure adapt-
ability to different map sizes, the map is decomposed into sub-
areas according to the inherent structure of the road network:
1) All rows and columns of the map are iterated and the indices
of the roads are stored temperately as sets Irow and Icol; 2)
The matrix of each region partitioned by the roads can be ob-
tained, resulting in a total of |Mr| = (|Irow|+1)×(|Icol|+1)
regions. The set of regions is represented as Mr; 3) Each
matrix is treated as a single node, and every cell within it
is traversed to extract feature vectors dk; 4) According to
the action space Ai of robot i, we assume that the adjacent
sub-areas on either side of a road are connected. It forms the
Fig. 3. Undirected graph for upper-level goal generator.
Fig. 4. Centralized PPO for sequential goal generation.
edges of the graph, with each sub-area represented as a node.
The complexity of graph extracting process is O(|M|). This
transformation is illustrated in Figure 3. The attributes of each
node in the graph are represented by a seven-dimensional
vector dk = [d0
k, . . . , d6
k], where its elements correspond to
the row and column of the sub-area’s center, the number of
rows and columns it occupies, the percentage of cells to be
assessed, the percentage of obstacles, and the percentage of
robots within the sub-area, respectively. It means that the actor
can also be used for some scenarios where only the distribution
of obstacles within each sub-area can be accessed without
requiring the exact locations of all obstacles.
2) Centralized PPO for sequential goal generation: PPO
has been one of the most popular DRL algorithms, which can
also be used in a centralized way for MMDP optimization.
It mainly contains a critic network and a centralized actor
network, as illustrated in Figure 4. The critic network on the
right takes the state information as input, which contains two
layer matrix. The first layer indicates the location of robots,
obstacles, roads, and free cells. The second layer contains the
’covered’ and ’to be covered’ cells. This two-layer matrix gets
through two Convolutional Neural Network (CNN) and gets
flatten into a vector before being fed into the GRU. The output
VΠ,⃗π(st) of critic network donates the expected accumulated
reward that could be obtained from current upper-level policy
Π and lower-level policy⃗π.
Different from multi-head centralized control, the actor
selects goals for each robot sequentially in each time step.
Specifically, the centralized policy can be represented as:
Π(⃗gt|st) =
N−1
Y
i=0
Πi(gt
i|st, qt
i, gt
0, . . . , gt
i−1)
(19)


## PDF page 7

7
Πi represents the parameter-sharing policy and three elements
are leveraged for decision-making: undirected graph st, real-
time coordinate qt
i of robot Ui, and the goals that have
been assigned to robots [gt
0, . . . , gt
i−1]. In order to minimize
computational requirements, we implemented two strategic
optimizations to streamline computation and memory usage.
First, the GCN-based feature extraction is performed only
once per timestep; the resulting embedding is then passed to
the GRU to generate goals for all robots, thereby avoiding
redundant GCN passes. Second, we replaced the traditional
multi-head output structure with a GRU network. This al-
lows the decision-making process for all robots to utilize
a shared hidden state, ensuring that memory consumption
remains constant regardless of the agent count. Here, a GCN is
introduced for graph embedding. The attributes of the nodes
in the graph are processed through a GCN for information
aggregation, followed by layer normalization and a mean
pooling layer, transforming them into a vector format. Mean-
while, the vectors qt
i and [gt
0, . . . , gt
i−1] are processed by fully
connected network. The vectors from these three components
are concatenated and then passed through a GRU network,
which outputs the mean values of two Gaussian distribution
[µr, µc] for the row and column in [0, 1]. The loss function of
actor and critic are defined as follow:
LA
h = E
h
min

wtA⃗π
′
h , clip(wt, 1 −ϵ, 1 + ϵ)A⃗π
′
h
i
(20)
LC
h = E


 
V⃗π
′
h (st) −
Tmax
X
t′=t
γt′−t · Rh(st′,⃗gt′)
!2

(21)
3) Mask for goal selection: To improve training efficiency,
a goal mask is proposed for goal selection phase. This mask
excludes fully covered sub-areas, taking remaining sub-areas
as potential candidates. With the sample distribution of row
N(µr, σ2
r) and column N(µc, σ2
c), where σ2
r and σ2
c are preset
constant representing the standard deviation, the sub-areas that
have been covered completely should be eliminated to promote
coverage within time frame Tmax. However, the introduction
of the mask changes the original sampling distribution, which
consequently impacts the importance sampling weight wt of
PPO, as shown by Equation 22.
wt =
N−1
Y
i=0
"
Πi(gt
i|·)
P
gt
i∈Mt+
r Πi(gt
i|·)/
Π
′
i(gt
i|·)
P
gt
i∈Mt+
r Π
′
i(gt
i|·)
#
(22)
where Mt+
r
donates the available sub-areas that have not been
fully covered at time step t. The obtain of Mt+
r
is straight
forward based on undirected graph. The feature vector dk of
each node is updated at each time step and the fifth element
d4
k denoting the percentage of remained cells can be leveraged
directly. The available set Mt
rk ∈Mt+
r
if d4
k > 0 at time
step t. If Mt+
r
= ∅, which means all the sub-areas have been
assessed, the current episode have been terminated at time step
t −1 in prior.
Based on the implementation of graph-based goal generator,
the trained goal generator can also be applied in scenarios
Fig. 5. Goal-oriented path planner.
where the exact positions of obstacles are unavailable, as long
as the obstacle distribution within each sub-area is known.
D. Goal-oriented Path Planner
With the assigned goal indicating ’where to go’ of each
robot, what an robot concerns is ’how to go’ based on local
observation, which has been proved in Two Stage Coverage
strategy [26].
A goal-oriented parameter sharing path plan-
ner is proposed for each robot, as illustrated in Figure 5.
To eliminate redundant information, an observation filter is
designed for state filtering, corresponding to the transition
from Part 1 to Part 2. The local observation for each robot is
constructed as a 5-layer matrix representing the locations of
obstacles, the historical trajectory, the cells already covered,
the projection of the assigned goal, and the positions of other
robots within the local observation range. It results in a 5×5×5
three-dimensional matrix centered on the robot in Part 2. The
observation encoder consists of a CNN layer followed by a
fully connected layer. Specifically, the input with 5 channels is
processed by a 3×3 convolutional layer with 8 filters and zero-
padding to preserve spatial dimensions. The resulting feature
maps are then flattened and projected into a 5-dimensional
embedding vector via two linear layers. Before obtaining the
distribution of action space, an action mask is used to filter
actions that move to free cells. Finally, the filtered distribution
of action space in part 4 is used for action sampling.
In order to optimize the lower-level path planning policy⃗
π, a popular decentralized execution algorithm MAPPO is
introduced for goal-oriented path planning, which is illustrated
as the ’lower-level Agent’ in Figure 2. It contains a centralized
critic network for policy evaluation and a parameter-sharing
actor for execution with local information, which equivalent
to the goal-oriented path planner mentioned earlier. The loss
function of actor and critic in MAPPO is defined as follows:
LA
l = E
h
min

wt
lA⃗π
′
l , clip(wt
l, 1 −ϵ, 1 + ϵ)A⃗π
′
l
i
(23)
LC
l = E


 
V⃗π
′
l
(st) −
Tmax
X
t′=t
γt′−t · Rl(st′,⃗gt′)
!2

(24)
wt
l =
N−1
Y
i=0
πi(at
i|ot
i)
π
′
i(at
i|ot
i)
(25)


## PDF page 8

8
Algorithm 1 Bi-level Reinforcement Learning
1: Initialize: The upper-level policy Π and critic net-
work, the lower-level policy π and critic network, replay
buffer Bh and Bl holding same capability batch size
for two-level agents respectively, the hyper-parameter
Mrow, Mcol, N, B for random grid map initialization
and Umax for update time.
2: for update time = 0, 1, . . . , Umax do
3:
for episode = 0, 1, . . . , batch size do
4:
initialize the environment according to Algorithm 2.
5:
for t = 0, 1, ..., Tmax do
6:
upper-level PPO generates goals⃗gt by sampling
from Π(⃗gt|st) for all robots.
7:
for i = 0, 1, ..., N −1 do
8:
lower-level MAPPO generates actions⃗at by
sampling from πold
i
(⃗at|st, gt
i) for each robot.
9:
end for
10:
Environment steps forward by joint actions⃗at and
two reward rt
h and rt
l are obtained by equation 26
and 27.
11:
if the entire area covered then
12:
Episode terminates.
13:
end if
14:
end for
15:
Store the trajectory into replay buffer Bh and Bl.
16:
if replay buffers are filled then
17:
Update PPO parameter with formula 20-22.
18:
Clear the replay buffer Bh.
19:
Update MAPPO parameter with formula 23-25.
20:
Clear the replay buffer Bl.
21:
end if
22:
Sample batch for training.
23:
Update the Q network θ and behavior-aware network
w and u.
24:
Replace the old network of PPO and MAPPO with
new network.
25:
end for
26: end for
E. Reward Function
The reward function, a crucial component for policy updates
in DRL, reflects the optimization objective. Two different
reward functions for upper-level agent Rh(s,⃗a) and lower-
level agent Rl(s,⃗g,⃗a) are designed respectively.
1) Upper-level reward function:
The reward function
Rh(s,⃗a) is designed to facilitate the coordinated scheduling
of robots to achieve a higher coverage percentage, which is its
primary focus. Thus, the upper-level reward function is defined
as follows:
rt
h = rc ×
 |S⃗P t+1| −|S⃗P t|

(26)
where rc donates the reward obtained for searching a new cell.
2) Lower-level reward function:
Since the information
available to robots includes the assigned goal and local ob-
servations, the lower-level reward function of the upper-level
agent should balance the exploration of new cells and the
approach toward the goal. The lower-level reward function is
defined as follows:
rt
l =
(
αrt
h + PN−1
i=0 sign(lt
gi −lt+1
gi ),
if △|S⃗P t+1| ≥1
αrp
c + PN−1
i=0 sign(lt
gi −lt+1
gi ),
if △|S⃗P t+1| = 0
(27)
where α denotes the weight of rp
c, rp
c represents the constant
penalty if no new cells are covered, and sign(·) represents the
sign function.
In summary, the pseudo code is given in Algorithm 1.
V. EXPERIMENT AND ANALYSIS
Extensive experiments were conducted to verify the perfor-
mance of the proposed method and validate its scalability in
real-world scenarios. These experiments run on a Workstation
with Linux version 6.8.0-49-generic powered by AMD EPYC
9754 128-Core Processor. The environment is developed with
Python and PyTorch. The training process is put on NVIDIA
GeForce RTX 3090Ti.
A. Experiment Settings
To simulate real-world scenarios, we incorporate various
randomnesses that may arise in practical situations, and devel-
oped a common grid map generator, as shown in Algorithm 2.
The randomness and connection of Mfree are guaranteed by
line 22-30 of Algorithm 2, where the generation of obstacles
is modeled as a process of one-by-one insert. The randomly
selected cell is turned into obstacle in each loop if Mfree
keeps connected for accessibility. The map generator supports
setting many parameters, including the size of map (in terms
of the number of rows Mrow and columns Mcol), the obstacle
density
|B|
|M|−|I|, and the number of robots N. Additionally,
fundamental randomnesses, such as the positions of obstacles
in different regions and the position of depot, are set as fixed
factors.
In the experiment, each robot has a five-dimensional action
space ai: up, down, left, right, and stay. The robot’s sensor
range is defined as a 3 × 3 matrix centered on itself, and it
can move only one grid per time step. Here, moving to a cell
occupied by a building will be recorded as a stay action. A cell
within the sensing range of a robot is considered be covered.
The objective of the MCPP is to maximize the coverage ratio
of all cells in the target region by multiple robots within the
given time frame Tmax.
Due to the variety of real-world coverage tasks, our method
and the learning-based baselines are trained to maximize the
coverage a grid map within 120 time steps using 4 robots on
a 25 × 25 grid, with 40% of the cells occupied by obstacles
aside from roads. The number of road is set as 10. The
scalability of our method is validated in The hyper-parameter
adopted in training process are presented in Table II. To
accelerate data collection, Ray structure is introduced, which
starts several processor and collects trajectories simultane-
ously. Each worker is allocated 2 CPUs, while the learner
is assigned 2 CPUs and 1 GPU. Additionally, the replay
buffer and parameter manager are provisioned with 2 CPUs


## PDF page 9

9
Algorithm 2 General Grid Map Generator
1: Input: The hyper-parameter Mrow, Mcol, N,
|B|
|M|−|I|
and quantity of roads |I| for random affected area initial-
ization.
2: Output: The matrix M for coverage search.
3: Initialize a empty matrix with Mrow rows and Mcol
columns.
4: |I|row ←UniformRandom(1, |I| −1).
5: |I|col ←|I| −|I|row.
6: Function SAMPLEINDICES(n, a, b, δ):
7:
if (b −a + 1) < (n −1)δ + 1 then
8:
Error: Range insufficient to satisfy condition.
9:
end if
10:
Initialize result set S ←∅
11:
while |S| < n do
12:
Select candidate c ←UniformRandom(a, b)
13:
if ∀x ∈S, |c −x| ≥δ then
14:
S ←S ∪{c}
15:
end if
16:
end while
17:
return S
18: End Function
19: Irow ←SAMPLEINDICES(|R|row, 1, Mrow −1, 3)
20: Icol ←SAMPLEINDICES(|R|col, 1, Mcol −1, 3)
21: Set rows r ∈Irow and columns c ∈Icol as roads in M.
22: for i = 0, 1, . . . , |B| do
23:
while 1 do
24:
Randomly select mrc ∈M \ I.
25:
if Mfree is connected then
26:
Set mrc as building.
27:
Break.
28:
end if
29:
end while
30: end for
31: Randomly select depot cell in free cell set Mfree, q0
0 =
· · · = q0
N−1 ∈Mfree
32: Return M
and 1 CPU, respectively. To ensure the reproducibility of
the experiments, each algorithm and ablation experiment is
trained across five independent runs with random seeds set to
{0, 1, 2, 3, 4}, respectively. During the testing phase, seed 42
is employed for map generation to validate the scalability on
unseen environments.
B. Benchmark Methods
In the experiments, four baselines are taken for comparison,
they are:
1) TSC: Two Stage Coverage (TSC) strategy is a state-
of-the-art method proposed in [26]. It is a two-stage
algorithm whose upper-level goal is generated by heuris-
tic method and only lower level is MAPPO algorithm.
The upper-level agent of TSC first extract all the single-
connected areas that have not been covered and set the
center points of them as potential goals. Second, the
goals are assigned by Hungarian algorithm. Finally, the
TABLE II
HYPERPARAMETER TABLE
Hyperparamters
Value
Row of discretized affected area map for training
25
Column of discretized affected area map for training
25
Available quantity of robot for training
4
The proportion of obstacles for training
0.4
Gradient clipping
1
Discounted factor
0.98
Number of worker in Ray
5
Maximum rollout length
120
Batch size
5×120
Learning rate of PPO and MAPPO actor networks
0.001
Learning rate of PPO and MAPPO critic networks
0.001
Gradient norm clipping of PPO and MAPPO
1.0
Entropy coefficient of PPO and MAPPO
0.01
Trust region of PPO and MAPPO
0.2
Update times for one sample batch
5
GCN embedding dim of goal generator
16
GRU hidden dim of goal generator
16
CNN kernel size of path planner
3
Fig. 6. Sensitive analysis on reward function.
lower-level MAPPO is utilized for action selection based
on assigned goal.
2) HiPPO: HiPPO is one of the representative hierarchical
reinforcement learning algorithms [61]. The proposed
network structure in this paper is applied to HiPPO
to ensure the justice, extending its applicability to the
resolution of MCPP tasks.
3) Greedy: In Greedy method, every robot moves along
the shortest path to the nearest uncovered cell given the
global status. Here, the shortest path is generated by A*
algorithm.
4) Gurobi: Gurobi is a well-performance mathematical
optimization solver used to find the global optimum
for the MCPP task. In order to keep the justice of
comparison, the upper bound of step Tmax is utilized as
well, which means the solution from Gurobi is allowed
to take less than Tmax steps if it is unnecessary.
C. Training Performance
The network parameters of our method and learning based
baselines are trained for 2000 episodes and the training curves
are shown in Figure 6. The X axis denotes the sampling
episode number and the Y axis denotes the coverage ratio.


## PDF page 10

10
(a) Ablation 1: key components
(b) Ablation 2: reward function
Fig. 7. Training curves of ablation experiments.
(a) Ours
(b) HiPPO
(c) TSC
Fig. 8. Trajectories of our method and baselines on the same sample map
TABLE III
MEAN AND 95 PERCENT CI OF KEY TRAINING CURVES
Attributes
Ours
HiPPO
TSC
Ours-Without-SATS
mean
85.125%
78.182%
70.185%
84.741%
95% CI
±10.589%
±15.428%
±16.870%
±11.212%
Each curve is plotted by 5 times training with random seeds
set as 0, 1, 2, 3, 4. The solid line and shaded region represent
the mean and the 95% confidence intervals, respectively.
The training curves demonstrate that our method out-
performs the state-of-the-art methods TSC for MCPP and
representative hierarchical reinforcement learning algorithm
HiPPO. It indicates that the replacement of upper-level heuris-
tic method with learning based algorithm is able to promote
the adaptability to different scenarios. Among the three curves,
our method shows the fastest improvement. It indicates that
providing goal points with long-term benefits in coverage
tasks can effectively accelerate training. To further enhance the
reliability of the comparison between different training curves,
the final means and 95% confidence intervals are provided in
Table III.
Several key components are proposed in this work, includ-
ing the bi-level learning based coverage algorithm, sequential
asynchronous training strategy, and graph-based goal gener-
ator. The necessity of these components need to be proved
by ablation experiments. The training curves are illustrated
as Figure 7, where SATS and PBRS stand for ’sequential
asynchronous training strategy’ and ’potential based reward
shaping’ respectively for space efficiency.
In Figure 7(a), during the ascending phase before 1000
episodes, the mean of the curve without SATS exhibits sig-
nificantly greater volatility; furthermore, its 95% confidence
interval is notably wider than that of the SATS-enabled curve.
Upon convergence of the strategies, the mean values and
the 95% confidence intervals become similar. These results
are consistent with our hypothesis. For the baselines without
SATS, importance sampling must be employed to account
for the evolving strategies of lower-level agents. Nevertheless,
with the same batch size, a larger gap between two distri-
butions introduces greater sample-based estimation variance
[27]. Although the importance sampling ratio is designed to
yield an unbiased expectation, the resulting variance in finite
samples often undermines the stability of the learning process.
Once the policies reach near-convergence, the distribution gap
is reduced and the performances of two curves are similar, as
shown in Table III.
The training curve of single layer MAPPO represents the
end-to-end training in stead of the bi-level structure. Two parts
of information are set as actor input of single-layer MAPPO,


## PDF page 11

11
containing the undirected graph st, real-time coordinate qt
i of
robot Ui. The hidden dimension of GCN utilized for undi-
rected graph st is 16 and a layer normalizer is followed, which
is same as it in goal generator. The output is the distribution
of lower-level action space⃗at. The main difference is that it
forms a direct connection between upper-level input and lower-
level output, highlighting the necessity of task decomposition.
The training curve maintains a slight upward trend, which
reflects the fundamental challenge in Reinforcement Learning:
the trade-off between exploration and exploitation. Decom-
posing complex tasks significantly reduces the difficulty of
solving individual sub-problems, which is one of the reasons
why various of two-stage methods and bi-level optimization
methods are proposed for complicated tasks. This rationale
explains the superior performance of decomposition-based
methods, including our method, HiPPO, and TSC.
In order to assess the impact of the reward formulation,
we trained models with different coefficients α, one model
without the sign(·) function, and one model using Potential-
Based Reward Shaping (PBRS) (see Figure 7(b)). The results
show that α = 0 eliminates the motivation to cover new cells,
resulting in a stagnant coverage rate. However, increasing α
beyond 1.5 compromises stability. The training curve without
sign(·) indicates that the short-term goal is necessary for
path planning. Moreover, When sign(·) is replaced by PBRS,
the training performance dropped by about 0.05 because the
distance to the goal provides redundant information for the
lower-level agent.
Considering
overall
performance
during
training,
our
method achieves a more than 6% and 14% improvement in
mean coverage compared with the two-stage baseline TSC
and the hierarchical reinforcement learning method HiPPO
respectively, while also yielding the narrowest 95% confidence
interval ±10.589%. The contribution of key components is as-
sessed in the ablation study through the sequential removal of
specific elements or methodologies. In particular, the training
curves without SATS align with the theoretical analysis in
Section IV-B. During the initial training ascent, the learning
curves without SATS are characterized by more pronounced
fluctuations. Although expectation bias is corrected by the
importance sampling ratio, the updates of lower-level agent
introduce external distribution divergence, leading to increased
sampling-based estimation variance. Once the policies reach
near-convergence, the total distribution gap is reduced and
the performances of two curves are similar. After the models
trained, they are utilized in scalability testing without fine-
tuning.
Fig. 8 illustrates a sample of visualized trajectories
of our method and baselines. Black dots denote the departure
grid of robots, while colored spheres represent individual robot
with path shown in corresponding colors. Light yellow regions
indicate the grids that have been covered by sensor.
D. Scalability Test
We tested the scalability of the above mentioned algorithms
for different map sizes, obstacle densities and robot numbers,
respectively, with the previous trained network parameters. In
order to keep the justice in comparison, all the methods are al-
lowed to terminal in advance if ∀c ∈Mfree have been arrived.
Fig. 9. Gurobi solutions with different time limits.
We generated 100 maps with the random seed set as 42. The
results are given in Table IV, V, and VI correspondingly. The
time costs of sequential decision model in these three tables
are obtained by averaging the accumulative decision-making
time cost of episodes. Each decision process is defined as the
interval between the acquisition of raw state information and
the generation of the lower-level joint actions. It should be
note that the coverage rates and time costs of Gurobi represent
the optimal solution in Table IV-VI to show the gap between
our solution to optimal solution. With the time limit given,
Gurobi is able to a solution as well, whose quality is evaluated
in Figure 9. Furthermore, some representative scenarios with
different map sizes, obstacle densities, and robot numbers are
selected to fine-tune the network parameters for 100 times
of update through curriculum learning, which is illustrated in
Table VII.
1) Performance in different map sizes: We tested the map
size from 5 × 5 to 45 × 45 without fine-tuning, while other
hyper-parameters are the same as training scenario. The scal-
ability on map size is conducted on 100 different maps. The
average coverage ratios and time costs for maximum 120 time
steps applied on every method are recorded in Table IV.
Our method shows higher coverage ratio than other methods
except the optimal solution obtained by Gurobi in small scale
problem. When it comes to the map larger than 10 × 10, the
label represents the optimal solution is not obtained in 10000
seconds.
One step further, since that a feasible solution can be
returned as well if time limit is set for Gurobi, the best
solutions within different time limits from 10s to 10000s are
evaluated in Figure 9. The results indicate that even with a
time limit of 10,000 seconds, the feasible solutions obtained
by Gurobi are insufficient for 15 × 15 maps, and the solver
struggles even further with 25×25 instances with 4 robots and
40 percent of obstacles. It should be noted that full coverage of
the map may not always be achievable due to the randomness
of obstacle distribution and the limitation of sensor range.
2) Performance in different obstacle densities: We tested
the obstacle densities in generated grid maps from 20% to 80%
and keep other hyper-parameters the same as them in training.
The coverage is conducted on 100 different grid maps and the
results are recorded in Table V. It shows that the coverage
ratio decreases as obstacle density increases. However, our


## PDF page 12

12
TABLE IV
COMPARISON ON DIFFERENT GRID MAP SIZE TO BE COVERED
Map Size
Ours
TSC
HiPPO
MAPPO
Greedy
Gurobi
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
5×5
96.280
1.432s
96.280
0.075s
96.280
1.174s
96.280
0.201s
86.840
0.812s
96.280
78.870s
5×10
97.400
1.737s
97.400
0.083s
97.400
1.298s
96.319
0.202s
89.160
1.894s
97.400
240.301s
10×10
98.580
2.519s
98.580
1.163s
98.580
2.263s
87.520
1.101s
92.860
4.752s
98.580
6166.810s
10×15
98.187
6.554s
94.853
0.308s
94.373
6.181s
76.853
0.335s
91.967
7.533s
\
> 1e4s
15×15
97.720
11.189s
91.262
0.310s
92.262
10.592s
64.488
0.241s
92.724
9.764s
\
> 1e4s
15×20
95.660
11.564s
85.546
0.302s
88.277
10.610s
60.606
0.323s
83.537
12.197s
\
> 1e4s
20×20
91.289
11.624s
82.060
0.305s
85.253
10.868s
49.054
0.333s
78.500
12.736s
\
> 1e4s
20×25
89.059
11.828s
77.968
0.319s
83.172
11.010s
47.999
0.340s
72.368
12.931s
\
> 1e4s
25×25
87.680
12.152s
73.817
0.320s
82.604
11.349s
44.377
0.351s
65.123
13.063s
\
> 1e4s
25×30
82.099
12.343s
62.570
0.334s
75.417
11.614s
37.482
0.382s
54.004
12.990s
\
> 1e4s
30×30
73.114
12.030s
51.104
0.326s
67.067
11.427s
31.902
0.377s
46.014
12.763s
\
> 1e4s
30×35
64.479
11.915s
48.969
0.337s
55.060
11.355s
28.407
0.366s
41.049
12.447s
\
> 1e4s
35×35
57.772
12.433s
41.977
0.320s
46.302
11.791s
25.116
0.363s
31.705
13.407s
\
> 1e4s
35×40
48.891
11.989s
35.097
0.303s
39.172
11.044s
19.910
0.366s
27.957
13.293s
\
> 1e4s
40×40
40.162
11.545s
26.748
0.307s
34.068
10.605s
15.235
0.355s
25.670
12.713s
\
> 1e4s
40×45
34.734
12.201s
26.147
0.327s
30.131
10.939s
15.010
0.415s
22.870
12.886s
\
> 1e4s
45×45
31.204
11.671s
24.832
0.337s
26.681
10.672s
11.568
0.412s
20.303
13.321s
\
> 1e4s
TABLE V
COMPARISON ON DIFFERENT DENSITY OF OBSTACLES IN GRID MAP
Density
Ours
TSC
HiPPO
MAPPO
Greedy
Gurobi
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
20%
91.885
11.791s
82.124
0.330s
84.699
11.056s
50.876
0.365s
78.533
12.943s
\
> 1e4s
30%
89.711
11.650s
75.664
0.308s
83.996
10.899s
48.329
0.335s
70.882
12.995s
\
> 1e4s
40%
87.680
12.152s
73.817
0.320s
82.604
11.349s
44.377
0.251s
65.123
13.063s
\
> 1e4s
50%
87.000
12.292s
70.412
0.322s
77.134
11.890s
41.289
0.373s
57.318
12.923s
\
> 1e4s
60%
81.914
12.418s
66.527
0.309s
69.110
11.977s
37.884
0.377s
52.645
12.838s
\
> 1e4s
70%
79.898
11.992s
60.233
0.335s
67.134
11.324s
33.788
0.334s
43.961
12.967s
\
> 1e4s
80%
73.880
12.186s
58.195
0.340s
60.081
11.588s
35.123
0.364s
43.226
12.919s
\
> 1e4s
TABLE VI
COMPARISON ON DIFFERENT QUANTITIES OF AVAILABLE ROBOTS FOR SEARCH MISSION
Robot
Ours
TSC
HiPPO
MAPPO
Greedy
Gurobi
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
Cov.
Time
2
70.624
11.745s
54.003
0.265s
54.604
11.009s
36.051
0.272s
57.104
12.767s
\
> 1e4s
3
82.581
11.854s
63.793
0.292s
65.742
11.314s
41.987
0.338s
60.523
12.437s
\
> 1e4s
4
87.680
12.152s
73.817
0.320s
82.604
11.349s
44.377
0.351s
65.123
13.063s
\
> 1e4s
5
90.308
12.310s
75.352
0.350s
79.498
11.732s
47.426
0.424s
67.011
13.061s
\
> 1e4s
6
92.928
13.069s
76.030
0.386s
84.322
12.289s
47.298
0.433s
71.114
13.435s
\
> 1e4s
7
93.670
13.616s
78.009
0.401s
85.547
12.867s
50.621
0.535s
73.805
13.125s
\
> 1e4s
8
95.439
13.986s
76.204
0.455s
87.910
13.160s
49.721
0.550s
76.000
13.125s
\
> 1e4s
method still outperforms the other methods. It indicates that
the goal-oriented path planner based on local information does
contribute for the scalability on obstacle densities. In terms
of time consumption, since full coverage is not achieved,
episodes do not terminate earlier. Thus, the time cost remains
similar across scenarios with different obstacle densities.
3) Performance in different robot numbers: Table VI shows
the test results on different robot numbers from 2 to 8, which
highlights another challenge that frequently encountered in
practice, that is the different numbers of available robots. The
coverage ratios and time costs are obtained form testing on
100 different grid maps. Our method consistently outperforms
other approaches when managing between 2 and 8 robots.
However, when the number of robots reaches 6, the increase
in coverage ratio becomes significantly slower. This is because
deploying more robots from the same depot location leads to
increased overlap in coverage near that area.
In Tables IV-VI, Gurobi requires substantial time to reach
the optimal solution, and in most cases the runtime exceeds
10000s. The results show that map size is the primary driver
of computation time. To assess the quality of feasible solution
obtained by Gurobi under different time limits, time limits are


## PDF page 13

13
TABLE VII
IMPROVEMENT OF METHODS WITH FINE-TUNING ACROSS SCENARIOS
Scenarios
Setting
Ours
TSC
HiPPO
NFT
FT
Improve
NFT
FT
Improve
NFT
FT
Improve
Map Size
15 × 15
97.720
98.091
+0.38%
91.262
93.097
+2.01%
92.262
93.017
+0.82%
35 × 35
57.772
59.499
+2.99%
41.977
45.235
+7.76%
46.302
48.116
+3.92%
45 × 45
31.204
35.361
+13.32%
24.832
27.065
+8.99%
26.681
29.636
+11.08%
Density
20%
91.885
94.465
+2.81%
82.124
85.286
+3.85%
84.699
91.403
+7.91%
60%
81.914
85.235
+4.05%
66.527
71.735
+7.83%
69.110
80.108
+15.91%
80%
73.880
76.126
+3.04%
58.195
65.400
+12.38%
60.081
66.299
+10.35%
Robot
2
70.624
72.216
+2.25%
54.003
59.481
+10.14%
54.604
67.179
+23.03%
6
92.928
94.049
+1.21%
76.030
80.995
+6.53%
84.322
88.404
+4.84%
8
95.439
96.188
+0.78%
76.204
78.201
+2.62%
87.910
91.395
+3.96%
set as 10s, 100s, 1000s, and 10000s and the quality of Gurobi’s
time-limited solutions are evaluated on four map sizes from
small to large, as shown in Figure 9. The results confirm that
even for a 10 × 10 map, it requires over 1000s to achieve more
than 40% coverage rate.
Compared with other methods, our method has slightly
higher time cost than the other methods while achieving best
performance. Considering both coverage ratio and time cost,
our method achieves a high coverage ratio with a manageable
decision-making time, under 15 seconds in total, with each de-
cision taking less than 0.12 seconds. This makes our approach
suitable for online decision-making in diverse environments.
4) Performance with network fine-tuning: To further eval-
uate scalability, the policy networks obtained from different
algorithms are updated 100 times with learning rate 0.001
in various representative scenarios, including different map
sizes, obstacle densities, and robot numbers. In Table VII, NFT
denotes the testing results without fine-tuning, FT represents
the results after fine-tuning, and the ’Improvement’ column
indicates the percentage of increase. The result shows that the
policy network trained by our algorithm has closer perfor-
mance to it after fine-tuning comparing with other baselines.
Experimental results demonstrate that, when models are
trained under identical conditions, proposed method consis-
tently outperforms existing baselines across map scales rang-
ing from 5×5 to 45×45, obstacle densities from 20% to 80%,
and configurations involving 2 to 8 robots. Furthermore, the
proposed approach exhibits significantly lower performance
variance following fine-tuning across most alternative scenar-
ios, indicating superior robustness compared to the baselines.
Although the time cost is higher than some state-of-the-art
methods, our algorithm spends less than 0.12 seconds per time
step on making decision for all the robots, which is suitable
for most emergency tasks.
VI. CONCLUSION
This paper addresses the MCPP problem, which is a fun-
damental and popular problem in robotics, through proposing
a novel scalable bi-level reinforcement learning (BiRL) algo-
rithm. Specifically, to cope with large-scale problems, a bi-
level optimization model is developed for MCPP. Meanwhile,
a scalable BiRL method is proposed, which consists of two
coupled layers. The upper-level goal generator assigns short-
term goals to robots and the lower-level path planner guides
the robots movements based on assigned goals and local ob-
servation. To deal with various of scenarios in reality, the GCN
and RNN are leveraged in goal generator and an information
filter is introduced in path planner, enabling the scalability on
different grid map sizes, available robot numbers, and obstacle
distributions. Due to the existence mutual influence on bi-
level policy optimization, a new importance sampling weight
is proposed for upper-level PPO to correct the extra bias in
expectation caused by lower-level updating. One-step further, a
sequential asynchronous training strategy is designed to reduce
the variance of sample-based estimation, resulting in a stable
training process before convergence. A general map generator
is also developed that is able to generate diverse scenarios
automatically for MCPP with various of random factors, which
can be a testbed for MCPP research. Experiments were con-
ducted on time-sensitive MCPP tasks. The proposed algorithm
outperforms other 4 baselines in both training convergence
speed and performance. We further test the scalability of our
method on unseen environments with different grid map sizes,
obstacle densities and robot numbers with the trained model,
which shows great balance on coverage ratio and computing
time. The results validate the adaptability and scalability of our
approach under a wide range of scenarios, which is essential
to its real-world applications on unseen environments.
This work can be extended from three aspects. First, as
in many cases, the robots may join and leave the team
dynamically, the dynamic coordination strategies for MCPP
can be investigated. Second, efforts can be made on the
collaboration of different types of robots in MCPP. Third,
more constraints on MCPP can be considered, including
robot energy consumptions, number of turns, and availability
of global information. Forth, the 3D MCPP can be further
considered which will extend the range of application of our
algorithm.
REFERENCES
[1] A. Zelinsky, R. A. Jarvis, J. Byrne, S. Yuta et al., “Planning paths of
complete coverage of an unstructured environment by a mobile robot,” in
Proceedings of international conference on advanced robotics, vol. 13.
Citeseer, 1993, pp. 533–538.


## PDF page 14

14
[2] J. Huang, Y. Luo, Q. Quan, B. Wang, X. Xue, and Y. Zhang, “An
autonomous task assignment and decision-making method for coverage
path planning of multiple pesticide spraying uavs,” Computers and
Electronics in Agriculture, vol. 212, p. 108128, 2023.
[3] Z. Zhang, X. Liu, and B. Feng, “Research on obstacle avoidance path
planning of uav in complex environments based on improved b´ezier
curve,” Scientific Reports, vol. 13, no. 1, p. 16453, 2023.
[4] D. Pour Arab, M. Spisser, and C. Essert, “3d hybrid path planning for
optimized coverage of agricultural fields: A novel approach for wheeled
robots,” Journal of Field Robotics, vol. 42, no. 2, pp. 455–473, 2025.
[5] L. Collins, P. Ghassemi, E. T. Esfahani, D. Doermann, K. Dantu,
and S. Chowdhury, “Scalable coverage path planning of multi-robot
teams for monitoring non-convex areas,” in 2021 IEEE International
Conference on Robotics and Automation (ICRA).
IEEE, 2021, pp.
7393–7399.
[6] H. Song, J. Yu, J. Qiu, Z. Sun, K. Lang, Q. Luo, Y. Shen, and
Y. Wang, “Multi-uav disaster environment coverage planning with
limited-endurance,” in 2022 International Conference on Robotics and
Automation (ICRA).
IEEE, 2022, pp. 10 760–10 766.
[7] J. Wu, L. Cheng, S. Chu, and Y. Song, “An autonomous coverage path
planning algorithm for maritime search and rescue of persons-in-water
based on deep reinforcement learning,” Ocean engineering, vol. 291, p.
116403, 2024.
[8] H. Azp´urua, G. M. Freitas, D. G. Macharet, and M. F. Campos,
“Multi-robot coverage path planning using hexagonal segmentation for
geophysical surveys,” Robotica, vol. 36, no. 8, pp. 1144–1166, 2018.
[9] S. Kazemdehbashi and Y. Liu, “An exact coverage path planning
algorithm for uav-based search and rescue operations,” arXiv preprint
arXiv:2405.11399, 2024.
[10] S. S. Alaviani and J. M. Velni, “Distributed multi-agent coverage path
planning over graphs with relaxed priority rule,” IEEE Transactions on
Vehicular Technology, 2024.
[11] J. Tang, Z. Mao, and H. Ma, “Large-scale multi-robot coverage path
planning on grids with path deconfliction,” IEEE Transactions on
Robotics, 2025.
[12] A. C. Kapoutsis, S. A. Chatzichristofis, and E. B. Kosmatopoulos, “Darp:
Divide areas algorithm for optimal multi-robot coverage path planning,”
Journal of Intelligent & Robotic Systems, vol. 86, pp. 663–680, 2017.
[13] J. Chen, C. Du, Y. Zhang, P. Han, and W. Wei, “A clustering-based
coverage path planning method for autonomous heterogeneous uavs,”
IEEE Transactions on Intelligent Transportation Systems, vol. 23, no. 12,
pp. 25 546–25 556, 2021.
[14] J. Tang and H. Ma, “Mixed integer programming for time-optimal multi-
robot coverage path planning with efficient heuristics,” IEEE robotics
and automation letters, vol. 8, no. 10, pp. 6491–6498, 2023.
[15] Tang, Jingtao and Ma, Hang, “Large-scale multi-robot coverage path
planning via local search,” in Proceedings of the AAAI Conference on
Artificial Intelligence, vol. 38, no. 16, 2024, pp. 17 567–17 574.
[16] R. Mitra and I. Saha, “Online on-demand multi-robot coverage path
planning,” in 2024 IEEE International Conference on Robotics and
Automation (ICRA).
IEEE, 2024, pp. 14 583–14 589.
[17] R. R. Murphy, “Human-robot interaction in rescue robotics,” IEEE
Transactions on Systems, Man, and Cybernetics, Part C (Applications
and Reviews), vol. 34, no. 2, pp. 138–153, 2004.
[18] Y. Tang, S. Qi, L. Zhu, X. Zhuo, Y. Zhang, and F. Meng, “Obstacle
avoidance motion in mobile robotics,” Journal of System Simulation,
vol. 36, no. 1, pp. 1–26, 2024.
[19] K. Hu, Z. Chen, H. Kang, and Y. Tang, “3d vision technologies for
a self-developed structural external crack damage recognition robot,”
Automation in Construction, vol. 159, p. 105262, 2024.
[20] M. Ramesh, F. Imeson, B. Fidan, and S. L. Smith, “Optimal partitioning
of non-convex environments for minimum turn coverage planning,”
IEEE Robotics and Automation Letters, vol. 7, no. 4, pp. 9731–9738,
2022.
[21] Y. Xu, M. Fang, L. Chen, G. Xu, Y. Du, and C. Zhang, “Reinforcement
learning with multiple relational attention for solving vehicle routing
problems,” IEEE Transactions on Cybernetics, vol. 52, no. 10, pp.
11 107–11 120, 2021.
[22] Y. Xu, M. Fang, L. Chen, Y. Du, G. Xu, and C. Zhang, “Shared dy-
namics learning for large-scale traveling salesman problem,” Advanced
Engineering Informatics, vol. 56, p. 102005, 2023.
[23] J. Chen, P. Wan, and G. Xu, “Cooperative learning-based joint uav
and human courier scheduling for emergency medical delivery service,”
IEEE Transactions on Intelligent Transportation Systems, vol. 26, no. 1,
pp. 935–949, 2024.
[24] A. K. Lakshmanan, R. E. Mohan, B. Ramalingam, A. V. Le, P. Veeraja-
gadeshwar, K. Tiwari, and M. Ilyas, “Complete coverage path planning
using reinforcement learning for tetromino based cleaning and mainte-
nance robot,” Automation in Construction, vol. 112, p. 103078, 2020.
[25] A. V. Le, D. T. Vo, N. T. Dat, M. B. Vu, and M. R. Elara, “Complete
coverage planning using deep reinforcement learning for polyiamonds-
based reconfigurable robot,” Engineering Applications of Artificial In-
telligence, vol. 138, p. 109424, 2024.
[26] L. Zhu, J. Cheng, H. Zhang, W. Zhang, and Y. Liu, “Multi-robot
environmental coverage with a two-stage coordination strategy via deep
reinforcement learning,” IEEE Transactions on Intelligent Transporta-
tion Systems, 2024.
[27] S. Chatterjee and P. Diaconis, “The sample size required in importance
sampling,” The Annals of Applied Probability, vol. 28, no. 2, pp. 1099–
1135, 2018.
[28] T. Dang, M. Tranzatto, S. Khattak, F. Mascarich, K. Alexis, and
M. Hutter, “Graph-based subterranean exploration path planning using
aerial and legged robots,” Journal of Field Robotics, vol. 37, no. 8, pp.
1363–1388, 2020.
[29] R. V. Nanavati, M. J. Coombes, and C. Liu, “Distributed multi-robot
source term estimation with coverage control and information theoretic
based coordination,” Information Fusion, vol. 111, p. 102503, 2024.
[30] C. Rhodes, C. Liu, P. Westoby, and W.-H. Chen, “Autonomous search of
an airborne release in urban environments using informed tree planning,”
Autonomous Robots, vol. 47, no. 1, pp. 1–18, 2023.
[31] C. Rhodes, C. Liu, and W.-H. Chen, “Autonomous source term esti-
mation in unknown environments: From a dual control concept to uav
deployment,” IEEE Robotics and Automation Letters, vol. 7, no. 2, pp.
2274–2281, 2022.
[32] J. Hu, H. Niu, J. Carrasco, B. Lennox, and F. Arvin, “Voronoi-based
multi-robot autonomous exploration in unknown environments via deep
reinforcement learning,” IEEE Transactions on Vehicular Technology,
vol. 69, no. 12, pp. 14 413–14 423, 2020.
[33] A. Yazici, G. Kirlik, O. Parlaktuna, and A. Sipahioglu, “A dynamic path
planning approach for multirobot sensor-based coverage considering
energy constraints,” IEEE transactions on cybernetics, vol. 44, no. 3,
pp. 305–314, 2013.
[34] M. Moarref and L. Rodrigues, “An optimal control approach to decen-
tralized energy-efficient coverage problems,” IFAC Proceedings Volumes,
vol. 47, no. 3, pp. 6038–6043, 2014.
[35] A. Munir, A. Dutta, and R. Parasuraman, “Energy-aware cover-
age planning for heterogeneous multi-robot system,” arXiv preprint
arXiv:2411.02230, 2024.
[36] V. P. Tran, A. Perera, M. A. Garratt, K. Kasmarik, and S. G. Anavatti,
“Coverage path planning with budget constraints for multiple unmanned
ground vehicles,” IEEE Transactions on Intelligent Transportation Sys-
tems, vol. 24, no. 11, pp. 12 506–12 522, 2023.
[37] K. Glock and A. Meyer, “Spatial coverage in routing and path planning
problems,” European Journal of Operational Research, vol. 305, no. 1,
pp. 1–20, 2023.
[38] J. Lu, B. Zeng, J. Tang, T. L. Lam, and J. Wen, “Tmstc*: A path planning
algorithm for minimizing turns in multi-robot coverage,” IEEE Robotics
and Automation Letters, 2023.
[39] Y. Xia, C. Chen, Y. Liu, J. Shi, and Z. Liu, “Two-layer path planning for
multi-area coverage by a cooperative ground vehicle and drone system,”
Expert Systems with Applications, vol. 217, p. 119604, 2023.
[40] A. Puente-Castro, D. Rivero, E. Pedrosa, A. Pereira, N. Lau, and
E. Fernandez-Blanco, “Q-learning based system for path planning with
unmanned aerial vehicles swarms in obstacle environments,” Expert
Systems with Applications, vol. 235, p. 121240, jan 2024.
[41] X. Zhou, X. Liu, X. Wang, S. Wu, and M. Sun, “Multi-robot coverage
path planning based on deep reinforcement learning,” in 2021 IEEE 24th
International Conference on Computational Science and Engineering
(CSE).
IEEE, 2021, pp. 35–42.
[42] Y. Huang, Y. Wang, Z. Li, H. Zhang, and C. Zhang, “A hierarchical
multi robot coverage strategy for large maps with reinforcement learning
and dense segmented siamese network,” IEEE Robotics and Automation
Letters, vol. 10, no. 1, pp. 444–451, 2024.
[43] R. Liu, J. Gao, J. Zhang, D. Meng, and Z. Lin, “Investigating bi-
level optimization for learning and vision from a unified perspective:
A survey and beyond,” IEEE Transactions on Pattern Analysis and
Machine Intelligence, vol. 44, no. 12, pp. 10 045–10 067, 2021.
[44] H. I. Calvete, C. Gal´e, S. Dempe, and S. Lohse, “Bilevel problems
over polyhedra with extreme point optimal solutions,” Journal of Global
Optimization, vol. 53, no. 3, pp. 573–586, 2012.
[45] J. Lu, C. Shi, G. Zhang, and D. Ruan, “An extended branch and bound
algorithm for bilevel multi-follower decision making in a referential-
uncooperative situation,” International Journal of Information Technol-
ogy & Decision Making, vol. 6, no. 02, pp. 371–388, 2007.


## PDF page 15

15
[46] E. S. H. Neto and ´A. R. De Pierro, “On perturbed steepest descent
methods with inexact line search for bilevel convex optimization,”
Optimization, vol. 60, no. 8-9, pp. 991–1008, 2011.
[47] Z. Wan, L. Mao, and G. Wang, “Estimation of distribution algorithm
for a class of nonlinear bilevel programming problems,” Information
Sciences, vol. 256, pp. 184–196, 2014.
[48] K. Ji, J. Yang, and Y. Liang, “Bilevel optimization: Convergence analysis
and enhanced design,” in International conference on machine learning.
PMLR, 2021, pp. 4882–4892.
[49] Y. Hu, W. Wang, H. Jia, Y. Wang, Y. Chen, J. Hao, F. Wu,
and C. Fan, “Learning to utilize shaping rewards: A new approach
of reward shaping,” in Advances in Neural Information Processing
Systems, H. Larochelle, M. Ranzato, R. Hadsell, M. Balcan, and
H. Lin, Eds., vol. 33.
Curran Associates, Inc., 2020, pp. 15 931–
15 941. [Online]. Available: https://proceedings.neurips.cc/paper files/
paper/2020/file/b710915795b9e9c02cf10d6d2bdb688c-Paper.pdf
[50] D. Gupta, Y. Chandak, S. Jordan, P. S. Thomas, and B. C. da
Silva,
“Behavior
alignment
via
reward
function
optimization,”
in Advances in Neural Information Processing Systems, A. Oh,
T. Naumann, A. Globerson, K. Saenko, M. Hardt, and S. Levine,
Eds., vol. 36.
Curran Associates, Inc., 2023, pp. 52 759–52 791.
[Online].
Available:
https://proceedings.neurips.cc/paper files/paper/
2023/file/a5357781c204d4412e44ed9cbcdb08d5-Paper-Conference.pdf
[51] J. Li, X. Hu, H. Xu, J. Liu, X. Zhan, Q.-S. Jia, and Y.-Q. Zhang,
“Mind the gap: Offline policy optimization for imperfect rewards,” arXiv
preprint arXiv:2302.01667, 2023.
[52] P. F. Christiano, J. Leike, T. Brown, M. Martic, S. Legg, and
D. Amodei, “Deep reinforcement learning from human preferences,”
in Advances in Neural Information Processing Systems, I. Guyon,
U. V. Luxburg, S. Bengio, H. Wallach, R. Fergus, S. Vishwanathan,
and R. Garnett, Eds., vol. 30.
Curran Associates, Inc., 2017.
[Online].
Available:
https://proceedings.neurips.cc/paper files/paper/
2017/file/d5e2c0adad503c91f91df240d0cd4e49-Paper.pdf
[53] A. Saha, A. Pacchiano, and J. Lee, “Dueling rl: Reinforcement learning
with trajectory preferences,” in Proceedings of The 26th International
Conference on Artificial Intelligence and Statistics, ser. Proceedings of
Machine Learning Research, F. Ruiz, J. Dy, and J.-W. van de Meent,
Eds., vol. 206.
PMLR, 25–27 Apr 2023, pp. 6263–6289. [Online].
Available: https://proceedings.mlr.press/v206/saha23a.html
[54] Z. Zheng, J. Oh, and S. Singh, “On learning intrinsic rewards for policy
gradient methods,” Advances in neural information processing systems,
vol. 31, pp. 4644–4654, 2018.
[55] S. Chakraborty, A. S. Bedi, A. Koppel, D. Manocha, H. Wang,
M. Wang, and F. Huang, “Parl: A unified framework for policy align-
ment in reinforcement learning from human feedback,” arXiv preprint
arXiv:2308.02585, 2023.
[56] H. Shen, Z. Yang, and T. Chen, “Principled penalty-based meth-
ods for bilevel reinforcement learning and rlhf,” arXiv preprint
arXiv:2402.06886, 2024.
[57] V. Thoma, B. Pasztor, A. Krause, G. Ramponi, and Y. Hu, “Contextual
bilevel reinforcement learning for incentive alignment,” 2024. [Online].
Available: https://arxiv.org/abs/2406.01575
[58] Y. Yang, B. Gao, and Y. xiang Yuan, “Bilevel reinforcement learning
via the development of hyper-gradient without lower-level convexity,”
2025. [Online]. Available: https://arxiv.org/abs/2405.19697
[59] J. Schulman, F. Wolski, P. Dhariwal, A. Radford, and O. Klimov, “Prox-
imal policy optimization algorithms,” arXiv preprint arXiv:1707.06347,
2017.
[60] D. Precup, R. S. Sutton, and S. Singh, “Eligibility traces for off-policy
policy evaluation,” 2000.
[61] A. Li, C. Florensa, I. Clavera, and P. Abbeel, “Sub-policy adaptation
for hierarchical reinforcement learning,” in International Conference
on Learning Representations, 2020, pp. 759–766. [Online]. Available:
https://openreview.net/forum?id=ByeWogStDS
Changsheng Qu received the B.S. degree in School
of Mechanical, Electrical and Information Engineer-
ing from Shandong University, Weihai, China, in
2021, and the M.Sc. degree in automation science
and engineering from Xi’an Jiaotong University,
Xi’an, China, in 2024. He is currently pursuing the
Ph.D. degree with the Department of Aeronautical
and Aviation Engineering, The Hong Kong Polytech-
nic University, Hong Kong.
His research interests include multi-agent col-
laboration, reinforcement learning, and emergency
management.
Gangyan Xu (Member, IEEE) received the B.S.
degree in automation and the M.E. degree in sys-
tems engineering from the Huazhong University of
Science and Technology, Wuhan, China, in 2009 and
2012, respectively, and the Ph.D. degree in systems
engineering from The University of Hong Kong,
Hong Kong, in 2016.
He is currently an Assistant Professor with The
Hong Kong Polytechnic University, Hong Kong.
Prior to that, he was an Assistant Professor with the
Harbin Institute of Technology, Shenzhen, China; a
Research Fellow with Nanyang Technological University, Singapore; and a
Research Assistant with the City University of Hong Kong, Hong Kong.
His research interests include data-driven optimization and control, intelligent
transportation systems, resilient engineering, and emergency management.
Dr. Xu is an Editorial Board Member of Advanced Engineering Informatics
and a Special Corresponding Expert of Frontiers of Engineering Management.
Pengfu Wan received the B.S. degree in industry en-
gineering from Nanjing University, Nanjing, China,
in 2021, and the M.Sc. degree in engineering enter-
prise management from The Hong Kong University
of Science and Technology, Hong Kong, in 2022.
He is currently pursuing the Ph.D. degree with the
Department of Aeronautical and Aviation Engineer-
ing, The Hong Kong Polytechnic University, Hong
Kong.
His research interests include data-driven opti-
mization and control, reinforcement learning, and
emergency management.
