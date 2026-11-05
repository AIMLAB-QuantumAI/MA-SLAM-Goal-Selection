## PDF page 1

R-FAC: Resilient Value Function Factorization
for Multirobot Efﬁcient Search With
Individual Failure Probabilities
Hongliang Guo
, Qi Kang
, Wei-Yun Yau
, Senior Member, IEEE, Chee-Meng Chew
, Senior Member, IEEE,
and Daniela Rus
, Fellow, IEEE
Abstract—This article investigates the resilient multirobot ef-
ﬁcient search problem (R-MuRES), which aims at coordinating
multiple robots to detect a “nonadversarial” moving target with
the minimal expected time. One unique characteristic of R-MuRES
among others is the possibility of individual robot’s malfunction
and withdrawal from the team during task execution, which results
in a variable number of searchers in the deployment phase and en-
tailsthatthepossibilityofteammemberfailuresmustbeconsidered
during the planning stage, particularly in the training phase. We
propose a resilient value function factorization (R-FAC) paradigm,
which constructs the central value function from individual ones in
a resilient manner, taking into account individual robots’ failures,
and ensures that the constructed central value function has the
minimal mean squared temporal difference error across various
team compositions. R-FAC stipulates that the individual global
maximum principle is satisﬁed for whichever team conﬁguration
and thus any functioning robot contributes positively to the remain-
ing team, as long as it executes the greedy policy with respect to the
factorized individual value function. Subsequently, we introduce
the variational value decomposition network (V2DN) as one of
the instantiated R-FAC algorithms. V2DN employs the log-sum-
exp mechanism to construct the central value function from in-
dividual ones, enabling it to take a varying number of robots’
individual value functions as inputs. Then, we explain why, specif-
ically for the multirobot search task, the log-sum-exp mecha-
nism is superior to the brute-force summation operation used in
the canonical value decomposition network (VDN), and compare
V2DN with state-of-the-art MuRES solutions as well as the vanilla
VDN algorithm in two canonical MuRES testing environments
and show that it achieves the best resiliency score when one or
several individual robots quit the team during task execution.
Furthermore, we validate V2DN with a real multirobot system in
a self-constructed indoor environment as the proof of concept.
Received 24 November 2024; revised 27 March 2025; accepted 17 April
2025. Date of publication 6 May 2025; date of current version 29 May 2025.
This work was is supported by A∗STAR under Grant C221518004 and Grant
SC36/19-000801-A041. This article was recommended for publication by As-
sociate Editor S. L. Smith and Editor P. Robuffo Giordano upon evaluation of
the reviewers’ comments. (Hongliang Guo and Qi Kang contributed equally to
this work.)
Hongliang Guo, Qi Kang, and Wei-Yun Yau are with the Institute for
Infocomm Research (I2R), Agency for Science, Technology and Research
(A∗STAR),, Singapore 138632 (e-mail: scott0793@gmail.com).
Chee-Meng Chew is with the National University of Singapore (NUS),,
Singapore 119077.
Daniela Rus is with the Computer Science, and Artiﬁcial Intelligence Labo-
ratory (CSAIL), Massachusetts Institute of Technology (MIT), Cambridge, MA
02139 USA.
This
article
has
supplementary
downloadable
material
available
at
https://doi.org/10.1109/TRO.2025.3567478, provided by the authors.
Digital Object Identiﬁer 10.1109/TRO.2025.3567478
Index
Terms—Individual
global
maximum
(IGM),
non-
adversarial moving target, resilient value function factorization
(R-FAC), resilient multirobot efﬁcient search, variational value
decomposition network.
NOMENCLATURE
List of Acronyms
CE-PG
Cross entropy regularized policy gradient.
CT
Centralized training.
CTDE
Centralized training and decentralized execu-
tion.
DE
Decentralized execution.
Dec-POMDP
Decentralized partially observable Markov de-
cision process.
DQN
Deep Q-network.
DRL-Searcher
Distributional reinforcement learning-based
searcher.
E-LOAM
LiDAR odometry and mapping with expanded
local structural information.
FHPE
Finite horizon path enumeration.
IGM
Individual global maximum.
MADDPG
Multiagent deep deterministic policy gradient.
MARL
Multiagent reinforcement learning.
MILP
Mixed integer linear programming.
MLP
Multilayer perceptron.
mSAC
Multiagent soft actor critic.
MuRES
Multirobot efﬁcient search.
MuRGS
Multirobot guaranteed search.
MuRRS
Multirobot reliable search.
PD-FAC
Probability density factorization.
R-FAC
Resilient value function factorization.
R-MuRES
Resilient multirobot efﬁcient search.
RS
Resiliency score.
TD
Temporal difference.
V2DN
Variational value decomposition network.
VDN
Value decomposition network.
w.p.
With probability.
w.r.t.
With respect to.
List of Major Notations Used in the Paper
Notations
Descriptions.
N
Number of robots in the predeployment phase.


## PDF page 2

G(V, E)
Search environment (represented as a graph).
V
Set of nodes, |V| = n.
E
Set of edges, |E| = m.
et
Target’s position at time t, et ∈V.
Γ
Target’s motion dynamics.
i
Robot index, i ∈{1, 2, . . . , N}.
p(i)
t
Robot i’s position at time t.
p(i)
≤t
robot i’s position sequence up to time t.
s(i)
t
Robot i’s embedded state vector at time t.
Ψ
Sequence encoding function (compress p(i)
≤t to s(i)
t ).
β
Time-discounted factor for Ψ.
Q(i)
Individual value function of robot i, represented by
MLP.
d
Number of hidden nodes of MLP for Q(i).
θ(i)
Parameter vector of the individual value function.
π(i)
Robot i’s policy (ϵ-greedy w.r.t. individual value
function)
ρ(i)
Robot i’s failure probability at any time step.
Qtot
Central value function.
rt
Team reward at time t.
rcap
Target capture reward.
δt
TD error at time t w.r.t. the central value function.
J
Objective of V2DN’s centralized training module.
α
Learning rate of V2DN’s centralized training mod-
ule.
η
Resiliency score.
tmax
Maximum allowed target capture time.
I. INTRODUCTION
M
URES has emerged as a prominent and interdisciplinary
research subject, situated at the conﬂuence of fundamen-
tal research and industrial applications. Here, we would like
to articulate that the term “MuRES” originates from [1], and
it refers to exactly the same moving target search problem as
deﬁned in [2], namely, multirobot efﬁcient search path-planning.
From the fundamental research standpoint, MuRES serves
as a practical and challenging experimental platform for ex-
ploring diverse domains related to artiﬁcial intelligence, in-
cluding MARL, game theory, and multirobot coordination and
exploration. In addition, MuRES represents a vital research
frontier in numerous industrial applications related to multiple
robots, such as search and rescue in hazardous environments [3],
collaborative source leakage detection [4], and surveillance and
monitoring for regional security [5]. The research challenges in
these applications entail effectively coordinating multiple robots
to explore an area and detect speciﬁc targets and/or anomalies
with high precision, accuracy, and efﬁciency, necessitating in-
novative multirobot coordinated search methodologies.
As a result, MuRES has garnered increasing attentions from
both academic professionals and industrial entrepreneurs over
the past several decades. However, despite its popularity, there
is a surprising lack of prior research speciﬁcally targeting the
R-MuRES problem. Speciﬁcally, the R-MuRES problem is to
coordinate a team of possibly faulty robots to search for a non-
adversarial moving target with the minimal expected detection
Fig. 1.
Illustration of an R-MuRES problem. Fig. 1(a) shows a simple mul-
tirobot search scenario, where two robots collaborate to search for one target,
which has 80% probability of residing in Node A and 20% probability of residing
in Node B. The robots can choose Action A (leading to Node A) or Action B
(leading to Node B), but both actions have a 30% failure probability, causing the
robot to malfunction and withdraw from the team. Fig. 1(b) shows the solution
quality comparison between canonical MuRES solution, e.g., model-based
algorithms and MARL-based solution, which essentially disperse the robots
to Node A and Node B, respectively, and the optimal R-MuRES solution
which conglomerates both robots at Node A for larger target capture probability,
considering potential robot failures. (a) R-MuRES scenario. (b) Solution quality
comparison.
time. In R-MuRES, some robots might malfunction and leave
the team during task execution, while the remaining multirobot
system must continue to function resiliently with a good overall
performance.1 In practice, it is not uncommon for robots to
suddenly malfunction during execution, resulting in the inabil-
ity to fulﬁll previously allocated tasks. Therefore, designing
a resilient MuRES algorithm which maintains up-to-standard
performance when facing (potential) individual failures is quite
beneﬁcial. Fig. 1(a) presents a simple yet illustrative example
highlighting the necessity of developing a dedicated R-MuRES
algorithm to solve the R-MuRES problem, as canonical MuRES
solutions, including model-based baselines, may not be capable
of delivering the optimal solution.
This article proposes the R-FAC paradigm as a guideline
for addressing the R-MuRES problem. The R-FAC paradigm
stipulates three critical requirements: 1) adherence to the IGM
principle, which mandates a positive relationship between the
central value function and any individual value function; 2)
the use of a variational central value function construction
mechanism capable of accommodating the varying number of
robot inputs; and 3) the minimization of mean squared TD error
across various functional team conﬁgurations. To instantiate the
R-FAC paradigm, we present the V2DN, which leverages the
log-sum-exp mechanism to construct the central value function
from individual ones, ensuring compliance with the IGM prin-
ciple and enabling seamless adaptation to varying number of
robots. We evaluate and benchmark V2DN’s performance in two
canonical MuRES testing environments, namely MUSEUM and
OFFICE [2], against state-of-the-art MuRES solutions as well as
the canonical VDN algorithm, and also validate the applicability
of V2DN with a real multirobot system in a self-constructed
indoor environment.
This article makes the following contributions to the ﬁeld
of multirobot search: 1) initiation of a new MuRES problem,
namely, R-MuRES, which has been surprisingly overlooked
1Note that the term “resilient” in the R-MuRES problem is different from the
term “reliable.” Multirobot reliable search refers to a new multirobot search
objective, meaning that the moving target needs to be detected “reliably,”
e.g., with the maximal target detection probability before a given deadline.


## PDF page 3

in the ﬁeld of multirobot search; 2) proposal of the R-FAC
paradigm, which outlines the critical requirements for an
R-MuRES solution, and introduction of V2DN as an instantiated
algorithm under the R-FAC paradigm; and 3) design of a
resiliency performance metric, namely, RS, to evaluate and
compare the performance of V2DN with several state-of-the-art
MuRES solutions in two canonical multirobot search testing
environments, with the results reported on a publicly accessible
leaderboard.
The rest of this article is organized as follows. In Section II, we
provide a brief literature review of multirobot search and MARL.
Then,weformulatetheR-MuRESproblemandintroducerelated
background knowledge of value function factorization (VFF)
in Section III. Next, in Section IV, we introduce the R-FAC
paradigm and its instantiated algorithm, V2DN, and then bench-
mark its performance in terms of the RS against several state-of-
the-art MuRES solutions in Section V. We then deploy V2DN
to a real multirobot system and demonstrate its applicability and
effectiveness in Section VI. Finally, Section VII concludes this
article.
II. LITERATURE REVIEW
Multirobot search involves the coordination of multiple robots
to search for one or more moving targets within a given envi-
ronment, and depending on the search objective, the research
ﬁeld can be roughly categorized into three main branches,
namely, MuRES, MuRRS, and MuRGS. MuRES seeks to ﬁnd a
joint search strategy which minimizes the expected search time,
while MuRRS aims to maximize the reliability metric based
on a predeﬁned reliability function over the search effort. In a
sense, MuRES can be considered as a special case of MuRRS,
where the reliability function is simply the search time itself.
MuRGS, on the other hand, coordinates the robots to ensure that
all moving targets in the environment are eventually detected,
regardless of their motion and sensing characteristics.
In this section, we present a concise overview of the MuRES
literature, along the taxonomies of 1) operating environments;
2) target’s motion behavior; 3) robot team’s sensing character-
istics; and 4) canonical MuRES methodologies. For MuRRS
and MuRGS related literature, readers may refer to [6] and [7],
respectively. Moreover, we brieﬂy review the recent trends in
MARL toward the end of this section as the R-FAC paradigm
is essentially targeting the MuRES problem from MARL’s per-
spective.
A. Multirobot Efﬁcient Search: General Introduction
Various perspectives can be used to partition the MuRES
literature, and this subsection describes it along the taxonomies
of the 1) operating environments; 2) target’s motion behavior;
and 3) robot team’s sensing characteristics.
From the operating environment’s perspective, the MuRES
literature can be divided into continuous environments and
discrete ones. The continuous environments can be bounded
and constrained by polygons or circles [8], [9], [10], or
unbounded and unstructured with stationary obstacles [3], [11].
On the other hand, discrete environments are described by
occupancy grid maps [12], [13] or topological graphs [1], [2],
[14], [15].
The target’s motion behavior also plays a signiﬁcant role
in designing corresponding multirobot search strategies. In the
MuRES literature, the target may remain stationary during
the search process [12], [16], [17], move in a nonadversarial
manner that is independent of the robot team’s search strat-
egy [1], [18], [19], or move adversarially in an attempt to evade
detection [9], [10], [20].
Finally, the robot team’s sensor characteristics, i.e., sensor
range, sensor accuracy, are also essential factors for categorizing
the MuRES literature. In continuous environments, the robot’s
sensor range can be circular [10], [21] or line-of-sight [22],
[23], detecting the target within a certain distance from the
sensor or along an unblocked straight line between the sensor
and target. In discrete environments, the sensor’s detection
range can be the same-node detection [1], [2], [24] or arbitrary
range detection [15], [25]. In addition, sensors can be perfect or
probabilistic, with perfect sensors always accurately detecting
the target within their range [2], while probabilistic sensors
have a probability of false negative and/or false positive
detections [1], [13], [15], [26].
One closely related work to the multirobot resilient search
problem investigated in this article is the risk-sensitive multi-
robot search studied in [27]. Shree et al. [27] proposed a risk-
averse multirobot search algorithm for hazardous environments,
where the robot team plans the search paths for moving targets
(e.g., victims) while actively avoiding dangerous locations based
on real-time observations. In contrast, our work focuses on the
multirobot resilient search problem, where robot failures occur
probabilistically and cannot be entirely avoided. The key chal-
lenge here is to develop planning strategies that ensure effective
search performance despite potential individual failures.
B. Multirobot Efﬁcient Search: Methodologies
The last section dissects the MuRES literature along various
taxonomies, and in this section, we focus on describing the
prevailing MuRES methodologies. To date, researchers have
developed many algorithms as MuRES solutions, which can
be roughly categorized into four main groups, namely, 1) model-
based algorithms, 2) swarm intelligence, 3) MARL, and (4)
game theory.
Model-based algorithms have been widely deemed as
the most canonical methods to solve the MuRES problem.
Algorithms within this category formulate the MuRES problem
into mathematical models, and utilize existing optimization
solvers to ﬁnd the optimal solution [2], [14], [15], [28]. For
instance, Asfora et al. presume the availability of the target’s
motion dynamics, its initial distribution, and the robot team’s
motion and sensor characteristics, and then establish a set of
mathematical equations describing the MuRES objective and
related constraints. In this way, MuRES is formulated as a MILP
problem, and the canonical optimization solver, i.e., Complex
Linear Programming Expert (CPLEX), is employed for the
optimal solution [15]. However, the method requires explicit
assumptions regarding the target’s behavior and the robot team’s


## PDF page 4

motion and sensor characteristics, which may not be entirely
accurate in practice. In addition, the MILP formulation, which
is essentially a centralized approach, may suffer from scala-
bility issues when the size of the problem or the number of
robots increases. Nonetheless, model-based algorithms remain
a powerful and widely used approach for solving the MuRES
problem, particularly in scenarios where the environment is
well-understood and the assumptions made in the modeling
process are reasonable.
Swarm intelligence serves as the most intuitive and
straightforward approach for addressing the MuRES problem.
Algorithms within this group involve designing various
agent-based mechanisms as the individual behavior guideline.
As each robot performs its own dynamics, the robot team, as
a whole, is exhibiting a certain group-level behavior for the
efﬁcient target search task [29], [30], [31], [32]. For example,
Li and Tan [31] designed a three-state ﬁnite state machine, and
the individual robots switch among the three states, i.e., search,
diffuse and target tracking, probabilistically, to achieve the
overall emerging group behavior for collective target search.
Generally speaking, swarm intelligence, which guides the
individual robot’s behavior, is a useful approach for collective
search with advantages of being scalable and robust against
various uncertainties. However, current swarm intelligence
methods lack a clear relationship between individual behavior
and the overall MuRES objective, which makes it challenging
to optimize performance through individual mechanism tuning
or redesign, limiting the optimization process to predesigned
local rules with uncertain global outcomes.
Learning-based approaches have recently emerged as a
promising solution to the MuRES problem, as evidenced in [1],
[10], [18], and [26]. Algorithms within this category treat
MuRES as a multiagent sequential decision-making problem
and typically cast it into the Dec-POMDP framework. Several
decentralized policy optimization algorithms are proposed, such
as MADDPG [26], CE-PG [1], PD-FAC [7]. However, it is
important to note that current learning-based algorithms assume
thatallrobotsarefunctioningproperlyduringthesearchprocess.
In reality, it is not uncommon that some robots might malfunc-
tion and leave the team during the task execution. Therefore,
this article aims at addressing the issue by proposing a resilient
MARL solution which accounts for the possibility of sudden
team member failures. Here, we would like to state the respective
advantages of model-based algorithms and learning-based algo-
rithms for the multirobot search problem. Model-based methods
necessitate a well-deﬁned, explicit model of the target’s motion
dynamics for planning. In contrast, when only target motion
samples are available (without an explicit analytical model),
learning-based methods provide a viable alternative. This dis-
tinction helps determine the applicability of each approach based
on the availability of target motion dynamics.
Finally, game theoretical approaches provide a unique set of
tools for addressing the MuRES problem with an “adversarially”
moving target. The fact that the target is moving adversarially,
i.e., avoids detection by the robots, presents a unique challenge
to all three categories of MuRES solutions described earlier,
in that the target may adapt to any preplanned multirobot
search strategy, thereby decreasing the system’s performance.
Algorithms within this category typically establish the MuRES
problem within the zero-sum game framework and propose
various (Nash) equilibrium-seeking algorithms [23], [33], [34]
or set constraints on the capabilities of the searching team of
robots that are required to succeed in the search task based on
the properties of the targets, the environment in which the targets
are located and the sensing modalities of the search team [35],
as solutions.
C. Multiagent Reinforcement Learning
Since the R-FAC paradigm is essentially targeting the MuRES
problem from MARL’s perspective, and the subsequently
instantiated V2DN is a new cooperative MARL algorithm for
the resilient MuRES problem with individual robot failures, in
this section, we deliver a brief literature review of cooperative
MARL for necessary contexts of R-FAC and V2DN. Interested
audiences are referred to [36], [37] for the comprehensive liter-
ature review.
As a subﬁeld of reinforcement learning, cooperative MARL
focuses on multiple learning agents which interact and collab-
orate with each other in a shared environment. The ﬁeld has
gained increasing attention in recent years, with the development
of novel algorithms and successful applications in various do-
mains, such as multirobot cooperation, multivehicle navigation.
Prevailing MARL algorithms typically formulate the underly-
ing mathematical problem within the Dec-POMDP framework.
They either decompose the system-level central value function
into individual ones with the VFF methods while adhering to the
IGMprinciple[38],[39],[40],[41],[42],ordirectlycalculatethe
(approximated) decentralized policy gradient for each individual
agent [43], [44], [45]. For example, Sunehag et al. [39] proposed
VDN, which represents the central value function as the sum-
mation of individual ones and uses back-propagation to update
the parameters of the individual value functions with the goal
of minimizing the average TD error of the reconstructed central
value function.
However, despite the success of cooperative MARL algo-
rithms in various domains, little attention has been paid to the
resiliency aspect of MARL, where some agents within the mul-
tiagent system might malfunction and quit the team during task
execution, without notifying others. In this article, we focus on
resilient MARL with its application to the R-MuRES problem,
by proposing 1) the R-FAC paradigm, which outlines the critical
requirements for a resilient MARL algorithm, and 2) V2DN as
an instantiated R-FAC algorithm for the R-MuRES problem.
III. PROBLEM FORMULATION AND BACKGROUNDS
In this section, we ﬁrst present R-MuRES’s problem setup
along the aspects of 1) the operating environment, 2) the target’s
motion model, 3) the robots’ sensing and motion model, and
then establish R-MuRES within the Dec-POMDP framework.
Subsequently, we introduce the canonical MARL algorithm,
namely, VDN, under the CTDE scheme. A list of major notations
used throughout this article is presented in the Nomenclature,
and we will also deliver brief explanations when they ﬁrst appear
in the main manuscript.


## PDF page 5

A. R-MuRES’s Problem Setup
The problem that we are studying is to coordinate a team of
N (possibly faulty) robots to detect and thereby capture one
nonadversarial moving target in a discrete environment.
The environment is represented by an undirected and con-
nected “unit cost” graph, G(N, E), where N (|N| = n) refers
to the set of nodes, and E (|E| = m) represents the set of edges.
The term “unit cost” means that the transition time of executing
any edge in G is exactly one time unit. Note that the “unit-cost”
assumptionisacommononeintheMuRESliteraturefordiscrete
environments, see [1], [7], [15], [26] as examples. In practice,
one may simply transform the nonunit-cost topological graph
into a unit-cost one by breaking the “long” edges into several
connected “unit-cost” subedges.
The target, whose position at time step t is denoted as et,
moves nonadversarially, i.e., the target’s motion is independent
of the robot team’s search strategy. In this article, we represent
the target’s motion dynamics as a stochastic transition matrix Γ,
which describes the target’s motion model, e.g., P[et+1|et] =
Γ(et, et+1). Note that the target’s motion model (Γ) needs to
respect G, i.e., (et, et+1) ∈E or et+1 = et, and is unknown to
the robot team.
The robots within the team possess perfect sensors, with
the same-node detection ability. For example, when robot i,
whose position at time step t is denoted as p(i)
t , resides in
the same node as the target does, i.e., p(i)
t
= et, the target
is detected by robot i, and the R-MuRES task is completed.
Denote robot i’s decision-making policy as π(i), which takes
as inputs an ever-growing position sequence, e.g., at time step
t, π(i) = π(i) 
p(i)
≤t

, where p(i)
≤t =

p(i)
0 , p(i)
1 , . . . , p(i)
t
⊤
indi-
cates robot i’s position sequence from time 0 to time t. The
decision-making policy (π(i)) dictates the next step position of
robot i, i.e., p(i)
t+1 = π(i) 
p(i)
≤t

. Similar to the target’s motion
model (Γ), the decision-making policy must respect G as well.
One unique characteristic of the R-MuRES problem is that
during task execution, some of the robots might malfunction
and quit the team without notifying others. For example, for
robot i, at any time step t, there is a certain probability (ρ(i))
that it would malfunction and quit the team, and thus cannot
execute π(i)
t
anymore, without notifying others. The objective
of R-MuRES is to reach a resilient and coordinated joint pol-
icy π =

π(1), π(2), . . . , π(N)⊤, with minimal expected time
to detect the nonadversarially moving target despite random
individual robot failures during task execution.
As the R-FAC paradigm and the subsequently instantiated
V2DN algorithm are treating the R-MuRES problem from
MARL’s perspective, we establish the R-MuRES problem
within the Dec-POMDP framework. A Dec-POMDP can be
describedasM = ⟨I, S, {Ai}, P, R, {Ωi}, O, γ⟩,whereI refers
to the set of agents, S indicates the set of states, Ai refers to
the set of actions for agent i, R is the team reward, Ωi is the
set of observations for agent i, P and O are state transition
probabilities and observation probabilities, respectively, γ is
the discount factor [46]. In the context of R-MuRES, robot i’s
current position p(i)
t
corresponds to its observation Ωi, and the
executing edge refers to action Ai. The discount factor γ = 1;
the instantiated team reward rt is set to be 1 at each normal
time step and rt = rcap if the moving target is captured by any
functioning robot, and the whole search process terminates.2
The objective is to ﬁnd the joint policy π, which maximizes the
cumulative team reward. Note that one unique characteristic of
the established Dec-POMDP is that the set of agents (I) is not
constant as the search process evolves, in that some agents might
malfunction and withdraw from the team during task execution.
B. Value Decomposition Network
As the R-FAC paradigm is essentially treating the R-MuRES
problem from cooperative MARL’s perspective, and the instan-
tiated V2DN algorithm under the R-FAC paradigm evolves from
the canonical VDN algorithm, we describe the mechanisms of
VDN in this section.
VDN is deemed as one of the prevalent cooperative MARL
methods along the direction of VFF [39]. The main assumption
thatVDNmakesisthatthejointcentralaction-valuefunctioncan
be additively factorized into individual value functions across
agents, i.e.,
Qtot(s, a) =
N

i=1
Q(i) 
s(i), a(i); θ(i)
(1)
where N is the total number of agents in the system, Qtot is the
joint central value function, and Q(i) indicates the individual
value function. s and a indicate the joint state and joint action
of the system, respectively, while s(i) and a(i) represent the indi-
vidual state and action, respectively. θ(i) refers to the parameter
vector of the individual value function.
VDN follows the CTDE scheme [43], in which the training
phase is performed in a centralized and ofﬂine manner and the
execution phase is implemented in a decentralized and online
way. With the team reward at time step t represented as rt, we
can get the TD error w.r.t. Qtot at time step t as
δt = rt+1 + γQtot
t+1 −Qtot
t
(2)
where δt denotes the TD error w.r.t. the central value function
at time step t. The training objective is to ﬁnd the optimal
values for θ(i), which minimize the system-level joint TD error
across all agents. This ensures that the learned value functions
align closely with the system’s overall objectives. During the
online decentralized execution (decentralized execution) stage,
each agent independently makes decisions using its individual
value function. Actions are selected following the ϵ-greedy
strategy [47], which balances exploration of new actions and
exploitation of known optimal actions to maximize long-term
rewards.
IV. R-FAC PARADIGM AND V2DN
This section presents R-FAC as the MARL’s solution
paradigm to the R-MuRES problem, and then introduces V2DN
2Here, rt is an instantiation of the random variable R.


## PDF page 6

as one of the instantiated algorithms under the R-FAC paradigm.
We analyze that V2DN adheres to the R-FAC paradigm, and
presents its pseudocode with the corresponding computational
complexity analysis.
A. R-FAC Paradigm
The R-MuRES problem is characterized by the potential
occurrence of individual robots’ malfunction and withdrawal
from the team during task execution. Therefore, it is im-
perative to design dedicated methodologies that exhibit re-
silience against such failures. In this context, the R-FAC
paradigm sets forth three essential requirements that a resilient
methodology for the R-MuRES problem must fulﬁll. Before
delving into these requirements, we introduce the following
deﬁnitions.
Deﬁnition 1 (Variational function): A function is said to be
variational if it is capable of accepting a varying number of
input variables. One example of a variational function is the
max operator, which calculates the maximum value of a vector
with potentially varying length.
Deﬁnition 2 (Central value function):
The central value
function, denoted as Qtot, represents the expected total reward
accumulated by the entire robot team.
Deﬁnition 3 (Individual value function):
The individual
value function, denoted as Q(i) (i ∈{1, 2, . . . , N}), serves as
the key ingredient to construct the central value function. It is a
utility function speciﬁc to each individual robot, taking as inputs
the robot’s local observations and actions.
Note that the individual value function, e.g., Q(i), does not
indicate the individual robot’s expected cumulative reward.
Rather, it is merely a utility function for constructing the central
value function. In this paper, we denote f as the construction
function which recovers the central value function from individ-
ual ones, i.e., Qtot = f(Q(1), Q(2), . . . , Q(N)). With the three
deﬁnitions, we present the R-FAC paradigm, which speciﬁes
the following three essential requirements for an algorithm to
qualify as an R-MuRES solution:
1) the central value function construction function (f) must
be variational;
2) the partial derivative of Qtot w.r.t. Q(i) must exist and
is greater than or equal to zero, i.e., ∀i ∈{1, 2, . . . , N},
∂Qtot/∂Q(i) ≥0;
3) the mean squared TD error w.r.t. Qtot is minimized.
The ﬁrst requirement of the R-FAC paradigm is to ensure
that the central value function construction process is capable
of accommodating a varying number of inputs, i.e., a varying
number of individual value functions; the second requirement
mandates that the IGM principle [38] is satisﬁed for whatever
team conﬁgurations, and hence any functioning individual robot
contributes to the team positively, and the third requirement
dictates the objective of the instantiated algorithm under the
R-FAC paradigm as the minimization of mean squared TD error
w.r.t. the central value function.
It is straightforward to verify that the vanilla VDN algo-
rithm satisﬁes all the three requirements dictated by the R-FAC
paradigm, and hence it can be deemed as one of the instantiated
R-FAC algorithms for the R-MuRES problem. Here, it is worth
noting that the padding technique in computer vision is usually
adopted when the convolution kernel “meets” the corner of
the image, with fewer inputs. The “same padding” technique,
which adds padding around the input so that the output feature
map has the same height and width as the input, is usually
applied. Typically, zero values are used for padding, which is
then deemed as zero padding. In the multirobot search context,
the “same padding” technique can be treated as one type of
the “variational” function, by simply treating the nonfunctional
robots’ Q-values as zeros. In this case, it is essentially the
canonical VDN algorithm.
However, the brute-force summation operator within VDN is
not well suited for the multirobot search problem, and we will
use an illustrative example to highlight the limitations of vanilla
VDN, i.e., resulting in the large mean squared TD error, in the
multirobot search context in Section V-A. In the next section, we
introduce the V2DN method, which employs the log-sum-exp
operation as the central value function construction function,
and serves as an improvement over the vanilla VDN algorithm
for the R-MuRES problem.
B. Variational Value Decomposition Network
The last section presents the R-FAC paradigm, which outlines
three essential requirements for the instantiated algorithm to
qualify as a resilient solution to the R-MuRES problem, and
points out that VDN satisﬁes all requirements and thus can
be deemed as one of the instantiated R-FAC algorithms. In
this section, we introduce the V2DN under the Dec-POMDP
framework, as another instantiated R-FAC algorithm for the
R-MuRES problem. V2DN follows the CTDE scheme. During
the DE stage, each robot simply follows the ϵ-greedy policy
w.r.t. its own individual value function (Q(i)). On the other hand,
duringtheCTstage,allindividualvaluefunctionsareaggregated
together to construct the central value function (Qtot), and the
related parameters are optimized to minimize the mean squared
TD error w.r.t. the constructed central value function. Fig. 2
depicts V2DN’s framework including both the CT module and
DE module, as well as the abstract algorithm ﬂow process.
1) Centralized Training for V2DN: There are two main chal-
lenges in designing V2DN’s CT module. First, the individual
value function, denoted as Q(i), takes as input an ever-growing
sequence of positions p(i)
≤t. The continuously expanding input
poses signiﬁcant difﬁculties in the parameterization process,
requiring efﬁcient methods to handle the dynamic nature of
the sequence while maintaining accurate function estimation.
Second, the construction of the central value function, Qtot,
must satisfy two crucial requirements: it needs to be varia-
tional, meaning it can adapt dynamically to varying inputs, and
it needs to remain positively correlated with each individual
value function Q(i). Meeting these requirements while ensuring
seamless integration across agents adds substantial complexity
to the design process.
In this article, we employ the sequence encoding function (Ψ)
to dynamically compress the position sequence that grows with


## PDF page 7

Fig. 2.
V2DN’s CTDE framework and the abstract algorithm ﬂow process. For the DE module, each robot, e.g., robot i, starts at position p(i)
0 ; calls the sequence
encoding function Ψ for state s(i)
t ; calculates the individual value function Q(i), and decides action a(i)
t
with ϵ-greedy policy. The robot executes a(i)
t , reaches
p(i)
t+1, and goes to a new round of execution process while saving related data into database. The CT module collects all robots’ trajectories and team reward
sequence, and updates each individual value function’s parameter vector (θ(i)), with the objective of minimizing the mean squared TD error w.r.t. Qtot.
time t into a ﬁxed length feature vector, i.e.,
s(i)
t
= Ψ

p(i)
≤t

(3)
where s(i)
t
is the embedded ﬁxed-length state feature vector,
and Ψ is the sequence encoding function. In V2DN, we simply
use the time-discounted encoding scheme [48] for state feature
embedding.3 Givenapositionsequence,e.g.,p(i)
≤t,andeachposi-
tion element has been represented with the one-hot embedding
scheme, the discounted encoding function embeds the feature
vector as follows:
Ψ(p(i)
≤t) =
t

k=0
βkp(i)
t−k
(4)
where 0 < β < 1 is the time-discounted factor, and p(i)
t−k ∈Rn
is robot i’s position at time step (t −k). With the embedded state
vector s(i)
t , we represent the individual value function Q(i) as
a MLP and denote the related parameters as θ(i) ∈Rkl, where
kl refers to the total number of parameters of the MLP. In this
way, we abstractly represent the parameterized individual value
functionattimesteptasQ(i)
t (s(i)
t , a(i)
t ; θ(i))orQ(i)
t
forsuccinct
representation.
In V2DN, the central value function, Qtot is constructed from
the individual value functions with the log-sum-exp operator
Qtot
t (st, at; θ) = log

i
exp Q(i) 
s(i)
t , a(i)
t ; θ(i)
(5)
where st and at are the system-level joint (embedded) state
feature vector and joint action at time step t, respectively, and
θ is the joint parameter vector. Note that (1) st, at and θ
are merely for symbolic representation convenience, and the
actual calculation of Qtot is relayed to the right-hand side of (5);
3Note that one may use more complex schemes such as gated recurrent unit
(GRU) [49] or transformer [50], for the state feature embedding.
and (2) the summation operation in (5) is to aggregate all the
remaining functional robots’ individual value functions, and the
total number is not necessarily equal to N, which is the number
of robots at the predeployment phase. Denoting the TD error at
time step t as δt, we have
δt = rt+1 + γQtot
t+1 −Qtot
t .
(6)
Note that γ = 1 and thus it can be omitted in (6). The objective
of V2DN’s CT module is to minimize
J

θ(1), θ(2), . . . , θ(N)
= 1
2
H−1

t=0
δ2
t
(7)
where H is the length of the collected multirobot search tra-
jectory. One may use the chain rule of multivariate calculus to
derive ∂J/∂θ(i) as follows:
∂J
∂θ(i) =
H−1

t=0
δt × ∂δt
∂θ(i)
= −
H−1

t=0
δt × ∂Qtot
t
∂θ(i)
= −
H−1

t=0
δt ×
exp Q(i)
t

i exp Q(i)
t
× ∂Q(i)
t
∂θ(i)
(8)
where ∂Q(i)
t /∂θ(i) can be derived with MLP’s backpropagation
mechanism.NotethatsincetheCTmodule’strainingobjectiveis
to minimize the mean squared TD error rather than the residual
error w.r.t. the central value function, we treat the parameters
of Qtot
t+1 as constant variables during the derivative derivation
process, and only focus on calculating the derivative w.r.t. Qtot
t .
This is the reason that Line 2 of (8) has only one partial derivative
term. Treating a part of parameters as constant variables is a
common scheme used in TD-related learning algorithms, such
as DQN [51].


## PDF page 8

With ∂J/∂θ(i), one may update θ(i) with stochastic gradient
descent, i.e.,
θ(i) = θ(i) −α ×
∂J
∂θ(i)
(9)
where α is the learning rate.
2) Decentralized Execution for V2DN: With the calculated
parameters for the individual value function, each robot can
update its decision-making strategy (policy) and execute it by
employing the ϵ-greedy policy framework [47]. This policy
balances exploration and exploitation. For instance, when robot
i encounters a speciﬁc (compressed) state denoted as s(i), it
evaluates its current set of possible actions. The robot follows the
ϵ-greedy approach to select an action a based on the following
rules.
1) Exploitation: With a probability of 1 −ϵ, the robot selects
the action that has the highest predicted value, as deter-
mined by its learned value function Q(i). Mathematically,
this is expressed as
a = arg max
a
Q(i) 
s(i), a; θ(i)
(10)
where Q(i) is the value function for robot i, parameterized
by θ(i).
2) Exploration: With a probability of ϵ, the robot selects
an action randomly from the set of all available actions
at the given state s(i). Each alternative action is chosen
with equal likelihood, computed as: ϵ/|A(s(i))|, where
|A(s(i))| represents the total number of available actions
at state s(i).
This approach ensures that the robot occasionally explores
other actions to discover potentially better strategies while pre-
dominantly exploiting its current knowledge to maximize the
accumulated reward.
C. Analysis of V2DN
The last section introduces V2DN, which comprises the CT
module and the DE module. In the CT module, we ﬁrst uti-
lize the time-discounted embedding scheme [48] to compress
each individual robot’s ever-growing position sequence into a
ﬁxed length feature vector, and then employ MLP to represent
the corresponding individual value function. The central value
function is constructed through the log-sum-exp operator, and
the MLP parameters are updated through stochastic gradient
descent to minimize the mean squared TD error w.r.t. the central
value function. In the DE module, each robot simply executes the
ϵ-greedy strategy w.r.t. the pretrained individual value function.
In this section, we ﬁrst validate that V2DN adheres to the R-FAC
paradigm, and then displays the pseudocode of V2DN’s central-
ized training and decentralized execution process, followed by
the corresponding computational complexity analysis.
1) V2DN’s R-FAC Paradigm Validation: We validate that
V2DN conforms to the R-FAC paradigm by checking the three
stipulated requirements in Section IV-A. First, it is straight-
forward to verify that the central value function construction
function, i.e., log-sum-exp, is variational and thus capable of
accommodating to a varying number of inputs. Second, we prove
thatthepartialderivativeofQtot w.r.t.Q(i) isgreaterthanorequal
to zero by introducing and proving the following theorem.
Theorem 1 (Variational IGM theorem):
The constructed
central value function has a strict positive relationship w.r.t.
the individual value function, regardless of the remaining
functional team composure, i.e., ∀i ∈{1, 2, . . . , N}, we have
∂Qtot/∂Q(i) > 0.
Proof: Calculating the derivative of Qtot w.r.t. Q(i) based on
(5), one can get
∂Qtot
∂Q(i) =
exp Q(i)

i exp Q(i) > 0.
(11)
From (11), we can see that for whatever team conﬁgura-
tion, the partial derivative of Qtot w.r.t. Q(i) is always strictly
greater than zero, and in the extreme case of only one remain-
ing functional robot, which leads to Qtot = Q(i), we still have
∂Qtot/∂Q(i) = 1, which still satisﬁes the positive relationship
requirement dictated by the R-FAC paradigm.
□
Finally, V2DN’s parameter update scheme is to minimize
the mean squared TD error w.r.t. the constructed central value
function, which satisﬁes the third stipulated requirement by
the R-FAC paradigm. Therefore, V2DN qualiﬁes as an instan-
tiated algorithm under the R-FAC paradigm for the R-MuRES
solution.
2) Pseudocode and Computational Complexity Analysis:
Armed with the understandings of V2DN’s variational construc-
tion function for Qtot, and the MLP’s parameter update objec-
tive, we present the pseudocode of V2DN’s centralized training
process in Algorithm 1, and put the pseudocode for V2DN’s
decentralized execution process in the publicly available github
website for paper’s overall ﬂow smoothness.
With the understanding of V2DN’s variational construction
function for Qtot and the MLP’s parameter update objective,
we present the pseudocode for V2DN’s centralized training
process in Algorithm 1. For better readability and maintaining
the overall ﬂow of the paper, the pseudocode for V2DN’s decen-
tralized execution process is provided in the publicly available
github website. Note that 1) Algorithm 1 takes, as inputs, the
precollected robot team’s trajectory data and the team reward
sequence from the decentralized execution process of V2DN;
2) Algorithm 1 depicts V2DN’s centralized training process for
only one epoch, and the DE module will then collect a new round
of robots’ trajectory information and team reward sequence with
the updated parameterized individual value functions for a new
centralized training epoch.
Next, we use the big O notation to analyze the computational
complexity of V2DN’s centralized training process. Note that
V2DN’s decentralized execution process is to simply let each
robot follow the ϵ-greedy strategy w.r.t. the pretrained individual
value function, and thus we skip the corresponding computa-
tional complexity analysis.
In this article, we express the computational cost of an oper-
ation through the number of ﬂoating-point operations (ﬂops).
A ﬂop is deﬁned as an addition, subtraction, multiplication,
or division of two ﬂoating-point numbers [52]. To evaluate
an algorithm’s computational complexity, we count the total


## PDF page 9

Algorithm 1: V2DN’s Centralized Training Process.
number of ﬂops; express it as a function (usually a polynomial)
of the dimensions of involved matrices and vectors, and simplify
the expression by ignoring all terms except for the leading
ones. Here, we wish to note that the use of ﬂops to analyze
an algorithm’s computational complexity is unconventional ac-
cording to [53], and we treat it as an informal discussion of the
algorithm’s operational cost.
Examining Algorithm 1, we ﬁnd that the core computational
load happens between Lines 2 and 12, which consists of two
loops. The ﬁrst loop contains a nested loop from Lines 3 to 5.
Line 4 involves joining two n-dimensional vectors resulting in a
computational complexity of O(n), and Line 5 calculates Q(i)
t
and Q(i)
t+1 by embedding the ever-growing position sequence
and utilizing an MLP to calculate the related value. The em-
bedding function has a worst-case computational complexity
of O(Hn). The MLP is conﬁgured as a 2n × h × 1 network,
where n is the number of nodes in G, and d is the number of
hidden nodes in the MLP. In this case, calculating Q(i) has a
computational complexity of O(2nd). Lines 3 to 5 loop for N
times for the nested loop, resulting in a computational complex-
ity of O(N × (n + 2(Hn + 2nd))), and we can express it as
O(Nn(H + d)) when dropping the nonleading terms. Similar
analysis can be applied to Lines 6 and 7, which yield the compu-
tationalcomplexityatO(2N)andO(3),respectively.Therefore,
the ﬁrst loop in Algorithm 1 has a computational complexity
of O(H(2N + 3 + Nn(H + d)), and can be represented as
O(HNn(H + d)).
The second loop (Line 11 to Line 12) involves the back-
propagation of the MLP, i.e., calculating ∂Q(i)
t /∂θ(i), which
results in a computational complexity of O(2nd). Based on
this, we calculate the computational complexity for Lines 11
and 12 as O(2ndNH) and O(2n), respectively. The second
loop runs for N times, and thus has a computational com-
plexity of O((2ndNH + 2n) × N), which can be simpliﬁed as
O(ndN 2H). Therefore, the total computational complexity of
the CT module for one epoch is O(HNn(H + d) + ndN 2H),
which can be expressed as O(H2Nn + HN 2dn). Therefore,
we conclude that the computational complexity of V2DN’s
centralized training module is polynomial w.r.t. the related pa-
rameters. Here, N represents the total number of robots; H is
the maximum trajectory length of all robots (accounting for
potential robot failures that may shorten certain trajectories);
n is the number of nodes in the environment graph G; and d is
the number of hidden nodes in the neural network for Q-value
approximation.
D. V2DN’s Application to Multitarget Search
So far, we have presented the V2DN algorithm as one solution
to the multirobot resilient search problem. In practice, detecting
only one target is quite limiting. In this section, we discuss the
application of V2DN to the multitarget search problem. First,
extending the application of V2DN to the multitarget settings is
straightforward, one may design state and action for each robot
in the same way as for the single-target use case. However, for
the team reward setting, rt is set to be −1 for each team action
that results in no target detection, and set to be Rcap for each
action that any robot detects an target. The Dec-POMDP process
will not terminate until the maximal allowed time is reached or
all robots become faulty. We will evaluate the performance of
V2DN for the multitarget search problem in Section V-E.
V. SIMULATION RESULTS AND ANALYSIS
In this section, we evaluate and compare V2DN under the
R-FAC paradigm with state-of-the-art MuRES solutions as well
asthevanillaVDNalgorithm,intwocanonicalmultirobotsearch
environments: MUSEUM and OFFICE[2]. For state-of-the-art
MuRES solutions, we select 1) CE-PG [1]; 2) PD-FAC [7];
3) DRL-Searcher [54]; 4) FHPE [2]; 5) MILP [15], and 6)
mSAC [55] twisted for the MuRES problem, referred to as
mSAC-Searcher. Note that 1) all selected baseline algorithms are
most recently proposed MuRES algorithms, and are resilient in
the sense that when one or several robots malfunction and quit
the team, the remaining robots are still functioning to search
for the moving target; 2) we do not include swarm intelligence-
based algorithms as baselines in that they typically apply to
continuous environments and the unique interagent communi-
cation and coordination mechanism prevents us from adapting
related algorithms to the topological environments used in this


## PDF page 10

TABLE I
ALGORITHMS’ META-PARAMETER CONFIGURATION
article; 3) FHPE and MILP are two canonical model-based
baselines for the MuRES problem. However, neither FHPE nor
MILP considers the possibility of individual robot failure, during
the model-based planning stage, and we simply assume that
all robots are functioning at their respective residing positions.
When evaluating the performance of the respective algorithms,
we randomly select a subset of the robots according to the preset
failure probability (the ρ value), and let them stay in the original
position without executing the plan.
The meta-parameter conﬁgurations for selected algorithms
as well as V2DN are presented in Table I. All algorithms are
(re-)implemented in Python 3.8 with publicly available source
code,4 and the experiments are conducted on a server eqipped
with an 8 core 16 threads 3.3 GHz CPU, 16 GB RAM, NVIDIA
RTX3080 and the 64-bit Ubuntu system.
In the following several sections, we ﬁrst present a simple yet
illustrative scenario to demonstrate the superior suitability of
the log-sum-exp operator in V2DN for addressing the resilient
multirobot search problem, as opposed to the brute-force sum-
mation employed in vanilla VDN. Subsequently, we evaluate
and compare the performance of V2DN with vanilla VDN as
well as CE-PG [1] in the example scenario depicted in Fig. 1(a)
for different failure probability values. Finally, we introduce a
novel resiliency performance metric speciﬁc to the R-MuRES
problem, namely, RS, and then utilize it as the performance met-
ric to benchmark the resiliency performance of V2DN against
vanilla VDN and state-of-the-art MuRES solutions in the two
canonical multirobot search environments, namely, MUSEUM
and OFFICE.
A. Central Value Function Construction Scheme Comparison
As mentioned toward the end of Section IV-A, the vanilla
VDN algorithm satisﬁes all three requirements dictated by the
R-FAC paradigm, and thus it also qualiﬁes as an R-MuRES
solution. The main difference between VDN and the subse-
quently proposed V2DN algorithm is that, for the central value
function construction, VDN uses the brute-force summation,
while V2DN employs the log-sum-exp mechanism. We argue
that speciﬁcally for the resilient multirobot search problem,
since the number of functioning robots is varying over time,
it is better to use the log-sum-exp mechanism, which makes the
constructedcentralvaluefunctionstablerwhenfacingindividual
4Source code is available at https://github.com/kevinkang1125/r-fac.
Fig. 3.
R-MuRES example and the log of mean squared TD error’s con-
vergence process comparison. Capture reward: rcap = 100; learning rate: α =
0.01; initialization: Q(1) = Q(2) = 0. (a) R-MuRES example 1. (b) TD-error
comparison.
failures, and thereby leads to a smaller mean squared TD error.
Next, we use a simple yet illustrative example to demonstrate
the superiority of log-sum-exp mechanism over brute-force
summation in constructing the central value function for the
R-MuRES problem.
Fig. 3(a) shows a simple resilient multirobot search use case,
where two (possibly faulty) robots residing in the robot depot
collaborate to search for one target, which resides in the target
depot. The robots need to navigate through Node A to the
target depot and thereby detect the target. The unique character-
istic of the referred R-MuRES problem is that each of the two
robots has a 30% failure probability of quitting the team when
navigating to Node A.
For theusecase, VDNwill represent thecentral valuefunction
at the robot depot (Qtot) as
Qtot =
⎧
⎪
⎪
⎪
⎨
⎪
⎪
⎪
⎩
Q(1) + Q(2)
w.p. 49%
Q(1)
w.p. 21%
Q(2)
w.p. 21%
0
w.p. 9%
(12)
where Q(1) and Q(2) are individual value functions at Node A,
for Robot 1 and Robot 2, respectively. On the other hand, V2DN
represents Qtot as
Qtot =
⎧
⎪
⎪
⎪
⎨
⎪
⎪
⎪
⎩
log

exp Q(1) + exp Q(2)
w.p. 49%
log

exp Q(1)
= Q(1)
w.p. 21%
log

exp Q(2)
= Q(2)
w.p. 21%
0
w.p. 9%.
(13)
Fig. 3(b) compares the convergence process of the mean-squared
TD error (represented on the logarithmic scale) between VDN
(the direct application of the padding technique to multirobot
search) and V2DN. From the ﬁgure, we observe that both VDN
and V2DN are capable of reducing the mean-squared TD error
during the initial learning stage. However, when considering
the ﬁnal converged mean-squared TD error, V2DN achieves
a notably smaller value compared to VDN (three orders of
magnitudesmaller).Theunderlyingreasonisthatthebrute-force
summation operator is not well suited for the use case of varying
number of inputs, and thus the constructed central value function
changes drastically as one robot quits the team, resulting in a
substantial increase in the TD error. On the other hand, the log-
sum-exp mechanism essentially functions as a soft maximum


## PDF page 11

Fig. 4.
Performance Comparison for different individual failure probabilities.
Capture reward: rcap = 100, learning rate: α = 0.01; initialization: Q(1)(A) =
Q(1)(B) = Q(2)(A) = Q(2)(B) = 0; ϵ = 0.1. (a) R-MuRES example 2. (b)
Performance comparison.
operator. When a robot quits the team, the constructed central
value function remains relatively stable, which contributes to
a more accurate estimation of the central value function, and
hence achieves a smaller mean squared TD error.
B. Performance Comparison in a Simple Scenario
In the last section, we use a simple yet illustrative example
to demonstrate that 1) the brute-force summation within VDN
leads to a large mean squared TD error when facing individual
robot’s failures; 2) the log-sum-exp mechanism within V2DN
behaves quite well in estimating the central value function
considering individual failures, and yields a much smaller mean
squared TD error. This subsection presents another simple
use case to showcase that V2DN outperforms state-of-the-art
MuRES solutions like VDN and CE-PG [1], in the resilient
MuRES problem with individual failure probabilities.
Fig. 4(a) depicts the scenario where two robots coordinate to
search for one target, which has an 80% probability of being in
Node A and a 20% probability of being in Node B. Both robots
can choose Action A (leading to Node A) or Action B (leading
to Node B). However, both actions have a common failure
probability denoted as ρ, which causes the robot to malfunction
and withdraw from the team. Upon careful calculation, we can
conclude that for ρ ≤0.25, separating the two robots to Node
A and Node B is the better strategy, while for 0.25 ≤ρ ≤1, it
is better to conglomerate both robots to Node A for the larger
successful target capture probability.
Fig.
4(b)
shows
the
performance
comparison
among
V2DN, VDN, and CE-PG for different ρ values (ρ ∈
{0.1, 0.2, 0.3, 0.4}). In the ﬁgure, we can see that 1) CE-PG
tends to disperse the robots to distinct nodes, due to the cross
entropy regularization term. Therefore, it performs well when
ρ is small but struggles to ﬁnd optimal solutions for larger ρ
values, e.g., ρ = 0.3, ρ = 0.4; 2) VDN, on the other hand, tends
to aggregate robots towards the high-rewarding search paths. It
performs well for larger ρ values but fails to ﬁnd the optimal
solution for ρ = 0.2; 3) V2DN leverages the strengths of both
VDN and CE-PG, by separating the robots to distinctive nodes
for small ρ values (e.g., ρ = 0.1, ρ = 0.2), while aggregating
robots to Node A for large ρ values (e.g., ρ = 0.3, ρ = 0.4).
Fig. 5.
Canonical multirobot search testing environments from [2], each room
is associated with the corresponding node number. Left: MUSEUM; Right:
OFFICE. (a) MUSEUM. (b) OFFICE.
C. Resiliency Performance Benchmark and Comparison in
Canonical Multirobot Search Environments
So far, we have used two simple use cases to demonstrate
that 1) V2DN achieves a much smaller mean-squared TD-error
when compared with the vanilla VDN algorithm, and 2) V2DN
outperforms or performs as well as VDN and CE-PG for a range
of individual failure probabilities. In this section, we further
evaluate and compare the resiliency performance of V2DN
with state-of-the-art MuRES solutions as well as VDN in two
canonical multirobot search environments, namely, MUSEUM
and OFFICE, whose layouts are displayed in Fig. 5.
We set up the R-MuRES problem in two multirobot search
testing environments as follows: 1) the robots are initialized at
the robot depot, i.e., Node 1 for MUSEUM and Node 43 for
OFFICE; 2) the target is initialized at a random node other than
the robot depot or its adjacent nodes and moves randomly at
each time step, choosing between the adjacent nodes or staying
in the current node with equal probabilities; 3) the maximal
allowed target capture time (tmax) is set to be 2n (n refers
to the number of nodes in Graph G), which means that we
terminate the simulation at 2n time steps if all robots within
the team malfunction or the evaluation algorithm fails to detect
the target within the given time limit; and 4) for each conﬁgu-
ration, the evaluating algorithm is tested for 1000 independent
times, and the corresponding algorithm’s expected target capture
time (μ) is estimated by the averaged target capture time over
1000 independent runs.
In addition, since R-MuRES is a newly proposed multirobot
search problem, there exists no speciﬁc performance metric
in the literature, to indicate the resiliency performance of a
multirobot system for moving target search in the face of in-
dividual failures. Therefore, we introduce the following concept
(Resiliency Score) to gauge how “resilient” a multirobot search
system is against individual robot failures.
Deﬁnition 4 (Resiliency score): The resiliency score (η) of
an R-MuRES algorithm is deﬁned as the percentage of the ego
algorithm’s expected target capture time w.r.t. the maximum
allowed target capture time.
Suppose that for the R-MuRES problem, the expected target
capture time of an algorithm is μ, and the maximum allowed
target capture time is tmax, we can calculate the resiliency score5
5The resiliency score (0 < η ≤1) of an algorithm is the smallerthe better.


## PDF page 12

TABLE II
PREDEPLOYMENT RESILIENCY SCORE COMPARISON BETWEEN V2DN AND STATE OF THE ARTS IN MUSEUM AND OFFICE
of the algorithm for the R-MuRES problem as
η = μ/tmax × 100%
(14)
where the maximum allowed target capture time tmax is
set to be 2n. In the following, we investigate two use
cases of resilience for the R-MuRES problem, namely
predeployment resilience, and in-execution resilience. For pre-
deployment resilience, all robots in the team are subject to a
certain failure probability (ρ) only in the predeployment stage,
and the remaining functioning robots in the execution stage
are always operational until the search task is completed. For
in-execution resilience, besides the predeployment failure prob-
ability, all robots are also subject to a certain failure probability
at each execution step.
1) Predeployment Resiliency Score Evaluation and Com-
parison: Table II presents the predeployment resiliency score
comparison amongst R-MuRES algorithms for different number
of robots (N) and different failure probabilities (ρ). Note that
each robot is subject to a failure probabilityρ before deployment,
in the extreme case that all robots are faulty, the target’s capture
time is set to be the maximum allowed target capture time,
i.e., tmax. The value range of N is selected according to the
guideline presented in [1], which states that 5 functional robots
are enough to perform the multirobot coordinated search task
in both testing environments, and more robots would bring the
navigation deadlock problem, which cannot be overlooked in
the two environments.
In the table, we observe that 1) V2DN achieves the best
resiliency score in most of the experiment conﬁgurations bar-
ring the two use cases where ρ = 0.1 and N = 5 in both
testing environments, and V2DN ranks the second. For the
two speciﬁc use cases, we conjecture that with the relatively
small ρ value (ρ = 0.1) and large number of robots (N = 5),
one may, to some extent, ignore the faulty probability and
simply disperse the robots into the environment for normal
search, which is what CE-PG does. 2) With large ρ values,
e.g., ρ = 0.3, V2DN dominates other algorithms in terms of the
resiliency score in both testing environments, in that no other
algorithm is speciﬁcally designed to consider individual robots’
failure.
2) In-Execution Resiliency Score Evaluation and Compari-
son: Table III displays the in-execution resiliency score com-
parison for different conﬁguration parameters, i.e., the number
of robots (N), the failure probability at each step (ρ). Note that
for the in-execution resiliency score evaluation, since at each
execution step, all robots are subject to a failure probability ρ, we
cannot set the value to be too high. For example, when we set ρ =
0.1, and there are N = 4 robots, it means that after 10 executions
steps, the expected number of malfunctioning robots is already
4. Therefore, when evaluating the in-execution resiliency score,
we set relatively smaller ρ values, i.e., ρ ∈{0.04, 0.06, 0.08},
which makes the robots endure a longer task execution
duration.
In the table, several noteworthy observations can be made: 1)
not surprisingly, V2DN ranks the ﬁrst in terms of the RS for most
experimental conﬁgurations, in that it explicitly incorporates the
individual robot’s failure into decision-making process, while
all other algorithms simply ignore it; 2) for the same N value,
when we increase ρ, RS increases for all algorithms; 3) for the
same ρ value, when we increase N, RS decreases. The later two
observations are rational, in that it conforms to the intuition that,
in general, more faulty robots would increase the search time in
expectation; on the other hand, more robots would decrease the
expected search time.
Furthermore, from Tables II and III, we can see that although
in theory, model-based methods would excel via online replan-
ning when individual robots fail or leave the team, provided
that there are no further robot failures in the future and all


## PDF page 13

TABLE III
IN-EXECUTION RESILIENCY SCORE COMPARISON BETWEEN V2DN AND STATE OF THE ARTS IN MUSEUM AND OFFICE
information can be communicated in real time to a central server
for the centralized replanning process. However, there are use
cases that do not strictly adhere to the two aforementioned
conditions, and hence will degrade the performance of the
model-based re-planning strategy. Use case 1: the remaining
team member might encounter probabilistic failure again, which
makes the strategy of simply replanning not an optimal one,
Fig. 1(a) presents such an illustrative example, where model-
based planning or replanning strategies produce a suboptimal
strategy via simply dispersing the robots into the environment.
Use case 2: the replanning process is essentially a centralized
strategy, which needs to gather all remaining robots’ status
information. In practice, when one or several robots fail and
quit the team, other robots might not know the information in
real time, and they are still following the previously calculated
search plan. In this case, the centralized replanning strategy is
unrealistic, and one needs a resilient multirobot search strat-
egy, which plans for the use case of individual robot failures
beforehand.
D. V2DN’s Scalability Evaluation in a 10 × 10 Grid World
The original two testing environments, namely MUSEUM
and OFFICE, are too “narrow,” in a sense that 5 robots already
achieve a good overall search performance. Simply increasing
the number of robots would not decrease the expected target
capturedtimesigniﬁcantly. Therefore, inthis section, wecreatea
10 × 10 grid world as the multirobot search testing environment,
where each robot and the moving target are situated at one of the
grids, as shown in Fig. 6(a). The target is deemed as captured
when any robot occupies in the same grid as the moving target
does. Fig. 4(b) shows the scalability test of V2DN for different
number of robots, different ρ values and different resilient use
cases, i.e., predeployment resiliency and in-execution resiliency.
Fig. 6.
V2DN’s scalability evaluation. (a) 10 × 10 grid world. (b) Perfor-
mance comparison.
Note that 1) tmax = n = 100, and we set the maximum number
of robots as 15 in that when the number of robots exceeds that
number, the collision avoidance process between robots become
a signiﬁcant issue.
E. V2DN’s Application to the Multitarget Search Problem
We evaluate the performance of V2DN for multitarget detec-
tion in the MUSEUM and OFFICE environments, respectively,
for different problem setups, e.g.„ different number of robots,
and different ρ values. We set the total number of targets as 20,
and the maximal allowed time is 2n, where n refers to the total
number of nodes in the environment.
Table IV presents the ﬁnal average number of captured targets
for different problem setups, e.g.„ different ρ values, different
number of robots, predeployment resiliency or in-execution re-
siliency use case. For each evaluation, the ﬁnal trained algorithm
is run for 1000 independent times, and the averaged number of
captured targets is reported in the Table. In Table IV, we can see
that as we increase ρ, the average number of captured targets
decreases. The underlying reason is that the individual robots


## PDF page 14

TABLE IV
V2DN’S PERFORMANCE EVALUATION FOR THE MULTITARGET SEARCH PROBLEM
TABLE V
ADVERSARIAL MOVING TARGET EXPERIMENT FOR V2DN (RESILIENCY SCORE)
are more likely to become faulty and thereby quit the team with
larger ρ values.
F. V2DN’s Application to Adversarial Moving Target Search
In this section, we evaluate V2DN’s performance when ap-
plied to the adversarial moving target search problem. First, the
V2DN algorithm can be directly applied to detect the simple
adversarial moving target. Here, the term “simple” refers to the
fact the the moving target just acts reactively to avoid being
detected. The target’s motion dynamics is to simply go to the
neighbor node which is the farthest from the search team, i.e., the
node whose distance to the nearest searcher is the largest. In
this case, we evaluate V2DN’s performance in both MUSEUM
and OFFICE environments for different ρ values, and report the
results in Table V. In the table, we can see that with increase
ρ values, the RS value increases, which means the robots spent
more time to detect the adversarial moving target.
However, for the superior adversarial moving target, e.g., the
target’s motion dynamics adapts with the robot team’s search
strategy. The overall problem becomes a zero-sum game, and
we need to employ game theory to let V2DN reach certain
equilibrium, e.g., Nash Equilibrium. We put it as one of the
future work directions.
G. Discussions
So far, we have evaluated V2DN’s application to the R-
MuRES problem, and also tested its performance for cases
of scalability, multitarget search and adversarial moving target
search. Here, we wish to articulate that learning-based methods
are not the only preferred solution scheme to the R-MuRES
problem proposed in this article.
Both model-based and learning-based approaches have their
respective advantages. Model-based algorithms are powerful
and widely used for solving the MuRES problem, particularly
when the environment is well-characterized and the assumptions
Fig. 7.
Experiment setup: Fig. 7(a) is a C30 robot, which acts as the moving
target; Fig. 7(c) is a S30 robot with embedded LiDAR and camera, used as
the robot testbed, and Fig. 7(b) shows the design map of the multirobot search
environment, which mimics a 12-room house. The target starts at Room 0, and
the robot team are initialized at Room 11. (a) C30 (Target). (b) Design map. (c)
S30 (Searcher).
in the modeling process hold. On the other hand, learning-based
methods excel in adapting robots’ behavior during interactions
with the environment, making them well-suited for search tasks
where the target’s motion dynamics and sensor characteristics
are not well modeled.
In summary, both model-based and learning-based ap-
proaches are capable of offering viable solutions to the
R-MuRES problem, and the choice between them should be
based on the availability of model parameters and training data
samples.
VI. SYSTEM INTEGRATION AND EXPERIMENTAL RESULTS
The last section evaluates and benchmarks V2DN’s perfor-
mance against state-of-the-art multirobot search algorithms in
two canonical simulation environments. In this section, we
deploy V2DN to a real multirobot system, and test its resilient
search functionality in a self-constructed indoor environment for
the R-MuRES problem as a proof of concept.
The robot testbed, as shown in Fig. 7(c), is a four-wheel
differential drive S30 robot, equipped with Velodyne’s Puck
LiDAR sensor and Intel RealSense camera for object detection.
We integrate our previously developed mapping and localization


## PDF page 15

Fig. 8.
Snapshot of the resilient multirobot search process.
Fig. 9.
V2DN’s learning curve comparison and ﬁnal multirobot search paths
illustration for different predeployment faulty probabilities (ρ). (a) Learning
curve. (b) ρ = 0.0. (c) ρ = 0.4.
module, namely, E-LOAM [56], as well as the canonical motion
planning and obstacle avoidance modules into the robot testbed.
On the other hand, the nonadversarially moving target is a dif-
ferential drive C30 robot, as shown in Fig. 7(a). Both robots and
the moving target are controlled by ROS. The self-constructed
indoor environment, whose design map is shown in Fig. 7(b),
mimics a 12-room housing environment, with four S30 robots
initiated at Room 11, and the moving target starting at Room 0.
The target moves probabilistically to Rooms 3 and 4 via Room
1, and to Rooms 5 and 6 via Room 2. Different colors indicate
different probabilities of the target residing in different rooms in
the ﬁnal time step, with the yellower the lower probability and
the redder the higher probability.
While a demonstrative video has been uploaded together with
the manuscript,6 Fig. 8 shows one snapshot of the integrated
multirobot search process, where the left half ﬁgure illustrates
the multirobot search system’s overall status via RViz; the top
right ﬁgure displays the bird’s-eye-view of the whole operational
system, and the four bottom right ﬁgures show all individual
searching robots’ local vision information.
We evaluate two use cases of the predeployment resiliency,
i.e., ρ = 0.0, and ρ = 0.4, with ρ = 0.0 indicating the normal
MuRES problem, and ρ = 0.4 corresponding to the R-MuRES
problem. Fig. 9 shows the mean learning curve comparison as
well as the correspondingly sketched ﬁnal multirobot search
paths for the two use cases. In the ﬁgure, we can see that (1)
when ρ = 0.0 [see Fig. 9(b)], V2DN is able to disperse the
robots in the environment for efﬁcient moving target search
and the target’s successful detection rate reaches 100% [as
indicated in Fig. 9(a)]; (2) when ρ = 0.4 [see Fig. 9(c)], since
the robots are subject to a high faulty probability, V2DN is
able to conglomerate two of the robots to Room 3, which has
6https://github.com/kevinkang1125/r-fac/tree/main/results.
the highest target residing probability, to compensate the indi-
vidual robots’ malfunction possibility for more efﬁcient target
search, and reach a 76% target detection rate [also shown in
Fig. 9(a)]. Both quantitative results are evaluated with 100 inde-
pendent trials, and also reported in the uploaded demonstrative
video.
VII. CONCLUSION AND FUTURE WORK
This article introduces a novel multirobot search problem,
namely, R-MuRES, whose unique characteristic is that the in-
dividual robots within the team might malfunction and quit
the team during task execution. We then propose the R-FAC
paradigm,whichoutlinesthreeessentialrequirementsforavalue
function factorized MARL algorithm to qualify as an R-MuRES
solution. Subsequently, an instantiated R-MuRES algorithm,
namely, V2DN is proposed and validated with both numerical
simulations in canonical multirobot search environments and
physical experiments on a real multirobot system.
In the future, we would like to extend/improve V2DN by
considering the following use cases: 1) when the individual
robot malfunctions, instead of quitting the team, it remains at
the current node and acts as a stationary sensor with the target
detection ability; 2) each robot is equipped with a probabilistic
sensor which introduces false negative and/or false positive
targetdetectionprobabilities,deviatingfromthecurrentassump-
tion of a perfect sensor; 3) the robot team is deployed to search
for the adversarial moving target, where the target adapts its
motion dynamics based on the robot team’s search strategy; and
4) the application of V2DN to heterogeneous robots and the
faster moving target. Moreover, we are also keen on analyzing
the theoretical bounds of the multirobot resilient search problem
when given the environment structure, target’s motion dynamics
and each robot’s failure probability.
REFERENCES
[1] H. Guo, Z. Liu, R. Shi, W.-Y. Yau, and D. Rus, “Cross-entropy regularized
policy gradient for multirobot nonadversarial moving target search,” IEEE
Trans. Robot., vol. 39, no. 4, pp. 2569–2584, Aug. 2023.
[2] G. Hollinger, S. Singh, J. Djugash, and A. Kehagias, “Efﬁcient multi-robot
search for a moving target,” Int. J. Robot. Res., vol. 28, no. 2, pp. 201–219,
2009.
[3] A. V. Nazarova and M. Zhai, “The application of multi-agent robotic
systems for earthquake rescue,” in Robotics: Industry 4.0 Issues &
New Intelligent Control Paradigms. Berlin, Germany: Springer, 2020,
pp. 133–146.
[4] L.-G. Pan, Q. Lu, X. Xie, J. Wang, and J. Wang, “A probability distribution
based cooperative search approach for stochastic source localization,” in
Proc. IEEE Int. Symp. Ind. Electron., 2018, pp. 585–590.
[5] L. Collins, P. Ghassemi, E. T. Esfahani, D. Doermann, K. Dantu, and
S. Chowdhury, “Scalable coverage path planning of multi-robot teams for
monitoring non-convex areas,” in Proc. IEEE Int. Conf. Robot. Automat.,
2021, pp. 7393–7399.
[6] G. Hollinger, A. Kehagias, and S. Singh, “GSST: Anytime guaranteed
search,” Auton. Robots, vol. 29, no. 1, pp. 99–118, 2010.
[7] W. Sheng, H. Guo, W.-Y. Yau, and Y. Zhou, “PD-FAC: Probability
density factorized multi-agent distributional reinforcement learning for
multi-robot reliable search,” IEEE Robot. Automat. Lett., vol. 7, no. 4,
pp. 8869–8876, Oct. 2022.
[8] R. Hu, N. Tan, and F. Ni, “A new scheme for cooperative hunting tasks
with multiple targets in dynamic environments,” in Proc. IEEE Int. Conf.
Robot. Biomimetics 2021, pp. 1816–1822.


## PDF page 16

[9] A. Asgharnia, H. M. Schwartz, and M. Atia, “Multi-invader multi-defender
differential game using reinforcement learning,” in Proc. IEEE Int. Conf.
Fuzzy Syst., 2022, pp. 1–8.
[10] C. de Souza, R. Newbury, A. Cosgun, P. Castillo, B. Vidolov, and D. Kuli´c,
“Decentralized multi-agent pursuit using deep reinforcement learning,”
IEEE Robot. Automat. Lett., vol. 6, no. 3, pp. 4552–4559, Jul. 2021.
[11] A. Goldhoorn, A. Garrell, R. Alquézar, and A. Sanfeliu, “Searching and
tracking people with cooperative mobile robots,” Auton. Robots, vol. 42,
no. 4, pp. 739–759, 2018.
[12] F. Yan, K. Di, J. Jiang, Y. Jiang, and H. Fan, “Efﬁcient decision-making for
multiagent target searching and occupancy in an unknown environment,”
Robot. Auton. Syst., vol. 114, pp. 41–56, 2019.
[13] X. Qin, X. Li, Y. Liu, R. Zhou, and J. Xie, “Multi-agent cooperative target
search based on reinforcement learning,” J. Phys.: Conf. Ser., vol. 1549,
no. 2, 2020, Art. no. 022104.
[14] H. Lau, S. Huang, and G. Dissanayake, “Probabilistic search for a moving
target in an indoor environment,” in Proc. IEEE Int. Conf. Intell. Robots
Syst., 2006, pp. 3393–3398.
[15] B. A. Asfora, J. Banﬁ, and M. Campbell, “Mixed-integer linear pro-
gramming models for multi-robot non-adversarial search,” IEEE Robot.
Automat. Lett., vol. 5, no. 4, pp. 6805–6812, Oct. 2020.
[16] J. Berger, N. Lo, and M. Barkaoui, “Static target search path planning
optimization with heterogeneous agents,” Ann. Operations Res., vol. 244,
pp. 295–312, 2016.
[17] T. Ma, S. Liu, and H. Xiao, “Location of natural gas leakage sources on off-
shore platform by a multi-robot system using particle swarm optimization
algorithm,” J. Natural Gas Sci. Eng., vol. 84, 2020, Art. no. 103636.
[18] W. Yue, X. Guan, and L. Wang, “A novel searching method using rein-
forcement learning scheme for multi-UAVs in unknown environments,”
Appl. Sci., vol. 9, no. 22, 2019, Art. no. 4964.
[19] R. Ravichandran, D. Ghose, and K. Das, “UAV based survivor search
during ﬂoods,” in Proc. Int. Conf. Unmanned Aircr. Syst., 2019,
pp. 1407–1415.
[20] J. Szklarski, L. Białek, and A. Szałs, “Paraconsistent reasoning in cops and
robbergamewithuncertaininformation:Asimulation-basedanalysis,”Int.
J. Uncertainty, Fuzziness Knowl.-Based Syst., vol. 27, no. 03, pp. 429–455,
2019.
[21] Z. Zhang, X. Wang, Q. Zhang, and T. Hu, “Multi-robot cooperative pursuit
via potential ﬁeld-enhanced reinforcement learning,” in Proc. IEEE Int.
Conf. Robot. Automat., 2022, pp. 8808–8814.
[22] I. Vandermeulen, R. Groß, and A. Kolling, “Sampling-based search for a
semi-cooperative target,” in Proc. IEEE/RSJ Int. Conf. Intell. Robots Syst.,
2020, pp. 4774–4781.
[23] J. Cui, D. Li, P. Liu, J. Qin, Y. Ma, and Z. Lu, “Game-model prediction hy-
brid path planning algorithm for multiple mobile robots in pursuit evasion
game,” in Proc. IEEE Int. Conf. Unmanned Syst., 2021, pp. 925–930.
[24] S. Yi, C. Nam, and K. Sycara, “Indoor pursuit-evasion with hybrid hier-
archical partially observable Markov decision processes for multi-robot
systems,” in Distributed Autonomous Robotic Systems, N. Correll, M.
Schwager, and M. Otte, Eds. Berlin, Germany: Springer International
Publishing, 2019, pp. 251–264.
[25] L.Gregorin,E.Freire,E.Carvalho,L.Molina,andS.Givigi,“Evolutionary
robotics applied to the multi-robot worst-case pursuit-evasion problem,” in
Proc. IEEE Annu. Ubiquitous Comput., Electron. Mobile Commun. Conf.,
2016, pp. 1–7.
[26] Y. Wang, L. Dong, and C. Sun, “Cooperative control for multi-player
pursuit-evasion games with reinforcement learning,” Neurocomputing,
vol. 412, pp. 101–114, 2020.
[27] V. Shree, B. Asfora, R. Zheng, S. Hong, J. Banﬁ, and M. Campbell,
“Exploiting natural language for efﬁcient risk-aware multi-robot SaR
planning,” IEEE Robot. Automat. Lett., vol. 6, no. 2, pp. 3152–3159,
Apr. 2021.
[28] H.Osooli,P.Robinette,K.Jerath,and R.Ahmadzadeh,“Amulti-robot task
assignment framework for search and rescue with heterogeneous teams,”
in Proc. IEEE/RSJ Int. Conf. Intell. Robots Syst. Adv. Multi-Agent Learn.-
Coordination, Percep., Control Workshop, 2023, pp. 1–6.
[29] Z. Ismail and M. Hamami, “Systematic literature review of swarm robotics
strategies applied to target search problem with environment constraints,”
Appl. Sci. (Switzerland), vol. 11, no. 5, 2021, Art. no. 2383.
[30] J. T. Ebert, F. Berlinger, B. Haghighat, and R. Nagpal, “A hybrid PSO
algorithm for multi-robot target search and decision awareness,” in Proc.
IEEE/RSJ Int. Conf. Intell. Robots Syst., 2022, pp. 11520–11527.
[31] J. Li and Y. Tan, “A probabilistic ﬁnite state machine based strategy for
multi-target search using swarm robotics,” Appl. Soft Comput., vol. 77,
pp. 467–483, 2019.
[32] M. Dadgar, M. S. Couceiro, and A. Hamzeh, “RbRDPSO: Repulsion-
based RDPSO for robotic target searching,” Iranian J. Sci. Technol., Trans.
Elect. Eng., vol. 44, pp. 551–563, 2020.
[33] Q. Yang and R. Parasuraman, “Game-theoretic utility tree for multi-robot
cooperative pursuit strategy,” in Proc. 54th Int. Symp. Robot., ISR Europe
2022, 2022, pp. 278–284.
[34] M. Casini and A. Garulli, “A two-pursuer one-evader game with equal
speed and ﬁnite capture radius,” J. Intell. Robot. Syst., vol. 106, no. 4,
2022, Art. no. 77.
[35] R. M. Francos and A. M. Bruckstein, “Search for smart evaders with
swarms of sweeping agents,” IEEE Trans. Robot., vol. 38, no. 2,
pp. 1080–1100, Apr. 2022.
[36] A. Oroojlooy and D. Hajinezhad, “A review of cooperative multi-
agent deep reinforcement learning,” Appl. Intell., vol. 53, no. 11,
pp. 13677–13722, 2023.
[37] S. Gronauer and K. Diepold, “Multi-agent deep reinforcement learning:
A survey,” Artif. Intell. Rev., vol. 55, no. 2, pp. 895–943, 2022.
[38] T. Rashid, M. Samvelyan, C. Schroeder, G. Farquhar, J. Foerster, and
S. Whiteson, “QMIX: Monotonic value function factorisation for
deep multi-agent reinforcement learning,” in Proc. Int. Conf. Mach.
Learn., PMLR, 2018, pp. 4295–4304.
[39] P. Sunehag et al., “Value-decomposition networks for cooperative multi-
agent learning based on team reward,” in Proc. Int. Conf. Auton. Agents
MultiAgent Syst., 2018, pp. 2085–2087.
[40] T. Rashid, G. Farquhar, B. Peng, and S. Whiteson, “Weighted QMIX:
Expanding monotonic value function factorisation for deep multi-agent
reinforcement learning,” Adv. Neural Inf. Process. Syst., vol. 21, no. 178,
pp. 1–51, 2020.
[41] J. Wang, Z. Ren, T. Liu, Y. Yu, and C. Zhang, “QPLEX: Duplex duel-
ing multi-agent Q-learning,” in Proc. Int. Conf. Learn. Representations,
2021.
[42] K. Son, D. Kim, W. J. Kang, D. E. Hostallero, and Y. Yi, “QTRAN:
Learning to factorize with transformation for cooperative multi-agent
reinforcement learning,” in Proc. 36th Int. Conf. Mach. Learn., 2019,
vol. 97, pp. 5887–5896.
[43] R. Lowe, Y. Wu, A. Tamar, J. Harb, P. Abbeel, and I. Mordatch, “Multi-
agent actor-critic for mixed cooperative-competitive environments,” in
Proc. Adv. Neural Inf. Process. Syst., 2017, pp. 6380–6391.
[44] J. Foerster, G. Farquhar, T. Afouras, N. Nardelli, and S. Whiteson, “Coun-
terfactual multi-agent policy gradients,” in Proc. 32nd AAAI Conf. Artif.
Intell., 2018, pp. 2974–2982.
[45] C. Yu et al., “The surprising effectiveness of PPO in cooperative
multi-agent games,” in Proc. Adv. Neural Inf. Process. Syst., 2022,
pp. 24611–24624.
[46] F. A. Oliehoek and C. Amato, A Concise Introduction to Decentralized
POMDPs, 1st ed. Berlin, Germany: Springer Publishing Company, Incor-
porated, 2016.
[47] R. S. Sutton and A. G. Barto, Reinforcement Learning: An Introduction,
2nd ed. Cambridge, MA, USA: The MIT Press, 2018.
[48] M.R.Roesch,A.R.Taylor,andS.Geoffrey,“Encodingoftime-discounted
rewards in orbitofrontal cortex is independent of value representation,”
Neuron, vol. 51, no. 4, pp. 509–520, 2006.
[49] J. Chung, C. Gulcehre, K. Cho, and Y. Bengio, “Empirical evaluation of
gated recurrent neural networks on sequence modeling,” in Proc. NIPS
2014 Workshop Deep Learn., 2014.
[50] A. Vaswani et al., “Attention is all you need,” in Proc. Int. Conf. Neural
Inf. Process. Syst., Red Hook, NY, USA: Curran Associates Inc., 2017,
pp. 6000–6010.
[51] V.Mnihetal.,“Human-levelcontrolthroughdeepreinforcementlearning,”
Nature, vol. 518, no. 7540, pp. 529–533, 2015.
[52] S. Boyd and L. Vandenberghe, Convex Optimization. Cambridge, U.K.:
Cambridge Univ. Press, 2004.
[53] M. R. Garey and D. S. Johnson, Computers and Intractability: A Guide
to the Theory of NP-Completeness. New York, NY, USA: W. H. Freeman,
1979.
[54] H. Guo, Q. Peng, Z. Cao, and Y. Jin, “DRL-Searcher: A uniﬁed
approach to multirobot efﬁcient search for a moving target,” IEEE
Trans. Neural Netw. Learn. Syst., vol. 35, no. 3, pp. 3215–3228,
Mar. 2024.
[55] Z. He, L. Dong, C. Song, and C. Sun, “Multiagent soft actor-critic based
hybrid motion planner for mobile robots,” IEEE Trans. Neural Netw.
Learn. Syst., vol. 34, no. 12, pp. 10980–10992, Dec. 2023.
[56] H. Guo, J. Zhu, and Y. Chen, “E-LOAM: LiDAR odometry and mapping
with expanded local structural information,” IEEE Trans. Intell. Veh.,
vol. 8, no. 2, pp. 1911–1921, Feb. 2023.


## PDF page 17

Hongliang Guo received the B.E. in mechanical en-
gineering and M.E. degree in electric and computer
engineering from the Beijing Institute of Technology,
Beijing, China, in 2005 and 2007, respectively, and
the Ph.D. degree electric and computer engineering
from the Stevens Institute of Technology, Hoboken,
NJ, USA.
He has been working as a Postdoc Researchers
with Almende, Nanyang Technological University
and Singapore MIT Alliance for Research and Tech-
nology, Singapore, respectively. In 2021, as a Scien-
tist he joins the Institute for Infocomm Research (I2R) in A∗STAR, Singapore.
His research interests include reliable path planning and learning under uncer-
tainties, and multi-robot efﬁcient search.
Qi Kang received the bachelor’s degree in mechan-
ical engineering from the Huazhong University of
Science and Technology (HUST), Wuhan, China, in
2021, and master’s degree in mechanical engineering
from the National University of Singapore (NUS),
Singapore, in 2023. He is currently working toward
the Ph.D degree in transportation with Northeastern
University (Boston). His research interest includes
safe reinforcement learning, autonomous ﬂeet man-
agement and multi-agent system.
Wei-Yun Yau (Senior Member, IEEE) received the
B.Eng. degree electrical engineering from the Na-
tional University of Singapore, Singapore, in 1992,
and the M.Eng. degree electrical engineering and
Ph.D. degree in electrical engineering from Nanyang
Technological University, Singapore, in 1995 and
1999, respectively.
He is currently with the Institute for Infocomm Re-
search, A∗STAR, Singapore, as the Head of Robotics
and Autonomous Systems Department. Since 2019,
he has been a Deputy Director (Technology) with the
Rehabilitation Research Institute of Singapore, Singapore. H has authored or
coauthored 13 patents granted and more than 150 publications. His research
interest includes intelligent robots, biometrics, robotic perception and navigation
and human-robot interaction.
Dr. Yau was the recipient of TEC Innovator Award 2002, Tan Kah Kee
Young Inventors Award 2003 (Merit), IES Prestigious Engineering Achievement
Awards 2006, and Standards Council Distinguished Award 2007.
Chee-Meng Chew (Senior Member, IEEE) received
the B.Eng. and M.Eng. degree in mechanical engi-
neering from the National University of Singapore
(NUS), Singapore, in 1991, and the S.M. and Ph.D.
degree in mechanical engineering from the Mas-
sachusetts Institute of Technology, Cambridge, MA,
USA in 1998 and 2000, respectively.
After completing his Ph.D. degree, he joined NUS
as an Assistant Professor with the Department of
Mechanical Engineering, where he is currently an As-
sociate Professor. His main research interests include
robot learning, autonomous systems, bioinspired and biomimetic systems, novel
actuation and mechanism, assistive device. He is currently a Senior Member of
IEEE.
Daniela Rus (Fellow, IEEE) received the Ph.D. de-
gree in computer science from Cornell University,
Ithaca, NY, USA.
She is the Andrew (1956) and Erna Viterbi Pro-
fessor of electrical engineering and computer science
and Director of the Computer Science and Artiﬁcial
Intelligence Laboratory, MIT, Cambridge, MA, USA.
Her research interests include robotics, mobile com-
puting, and data science.
Dr. Rus is a Class of 2002 MacArthur Fellow, a
Fellow of ACM and AAAI, and a Member of the
National Academy of Engineering, and the American Academy for Arts and
Science.
