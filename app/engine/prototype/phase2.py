"""Exploratory engineering fit. Refuses group-overlapping evaluation."""
import math
def predict(model,vector):
 score=model['initial_log_odds']
 for tree in model['trees']:
  n=0
  while tree['left'][n]!=-1:n=tree['left'][n] if vector[tree['feature'][n]]<=tree['threshold'][n] else tree['right'][n]
  score+=model['learning_rate']*tree['value'][n]
 p=1/(1+math.exp(-max(-700,min(700,score))))
 return {'verdict':'TRUE_POSITIVE' if p>=.5 else 'FALSE_POSITIVE','score_tp':p,'score_is_calibrated':False,'status':'EXPLORATORY_ENGINEERING_ONLY'}
def validate_groups(train_groups,test_groups):
 if set(train_groups)&set(test_groups):raise ValueError('Shared ancestry across train/test; independent evaluation prohibited')
 if len(set(train_groups))<3:raise ValueError('Insufficient training groups for grouped calibration')
