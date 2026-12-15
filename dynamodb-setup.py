import boto3,os
c=boto3.client("dynamodb",region_name=os.getenv("AWS_REGION","ap-south-1"))
for name,keys,attrs in [
("BloodBridgeUsers",[{"AttributeName":"pk","KeyType":"HASH"}],[{"AttributeName":"pk","AttributeType":"S"}]),
("BloodBridgeRequests",[{"AttributeName":"pk","KeyType":"HASH"},{"AttributeName":"sk","KeyType":"RANGE"}],[{"AttributeName":"pk","AttributeType":"S"},{"AttributeName":"sk","AttributeType":"S"}]),
("BloodBridgeInventory",[{"AttributeName":"pk","KeyType":"HASH"},{"AttributeName":"sk","KeyType":"RANGE"}],[{"AttributeName":"pk","AttributeType":"S"},{"AttributeName":"sk","AttributeType":"S"}])]:
 try:c.create_table(TableName=name,KeySchema=keys,AttributeDefinitions=attrs,BillingMode="PAY_PER_REQUEST");print("Created",name)
 except c.exceptions.ResourceInUseException:print("Exists",name)
